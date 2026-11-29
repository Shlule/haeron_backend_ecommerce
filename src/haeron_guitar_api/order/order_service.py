from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import transaction
from django.db.models import Prefetch, Q, Sum
from django.utils import timezone

from ..models import Instrument, Order, OrderItem, Part, PartModel, PartModelOption, Payment
from ..payments.payment_service import PaymentService
from ..production import order_lines
from ..production.production_service import ProductionService
from .order_emails import OrderEmails
from .shipping import CARRIERS, carrier_options, serialize_shipment

STATUSES = dict(Order._meta.get_field("status").choices)
STATUS_LABELS = {"awaiting_validation": "en attente de validation", "pending": "validée", "paid": "payée",
                 "processing": "en fabrication", "shipped": "expédiée", "completed": "livrée", "cancelled": "annulée"}


class OrderService:
    """Orders as seen by the back-office : list, technical sheet of each item, status change."""

    @staticmethod
    def list(offset=0, limit=50, status=None, search=None):
        orders = Order.objects.annotate(item_count=Sum("order_items__quantity")).order_by("-created_at")
        if status:
            orders = orders.filter(status=status)
        text = (search or "").strip()
        if text:
            orders = orders.filter(
                Q(uuid__istartswith=text)
                | Q(email__icontains=text)
                | Q(first_name__icontains=text)
                | Q(last_name__icontains=text)
                | Q(city__icontains=text)
            )
        limit = max(1, min(limit, 200))
        return {
            "totalCount": orders.count(),
            "results": [OrderService._summary(order) for order in orders[offset : offset + limit]],
        }

    @staticmethod
    def detail(order_uuid):
        order = (
            Order.objects.select_related("partner").prefetch_related(
                Prefetch("order_items", queryset=OrderItem.objects.order_by("pk")),
                Prefetch("payments", queryset=Payment.objects.order_by("created_at")),
                # what the workshop delivers for each line
                Prefetch(
                    "order_items__instruments",
                    queryset=Instrument.objects.select_related("master_part", "instrument_model").order_by("created_at"),
                ),
                Prefetch("order_items__parts", queryset=Part.objects.select_related("part_model").order_by("created_at")),
            )
            .filter(uuid=order_uuid)
            .first()
        )
        if order is None:
            return None
        items = list(order.order_items.all())
        payments = list(order.payments.all())
        unpaid = ["pending", "expired"]  # Stripe pages opened without paying
        catalog = OrderService._catalog(items)
        line_kinds = order_lines.kinds(items)
        return {
            **OrderService._summary(order, item_count=sum(item.quantity for item in items)),
            "phone": order.phone,
            "address": order.address,
            "postalCode": order.postal_code,
            "country": order.country,
            "termsAcceptedAt": order.terms_accepted_at.isoformat() if order.terms_accepted_at else None,
            "colourTermsAcceptedAt": order.colour_terms_accepted_at.isoformat() if order.colour_terms_accepted_at else None,
            "userId": str(order.user_id) if order.user_id else None,
            # partner code used : discount given, and the partner who earns a commission (see partners/)
            "partner": (
                {
                    "id": str(order.partner_id),
                    "name": order.partner.name,
                    "code": order.partner_code,
                    "discountPercent": float(order.discount_percent),
                    "discount": float(order.discount_amount),
                    "commissionPercent": float(order.commission_percent),
                }
                if order.partner_id
                else None
            ),
            # Stripe pages left without paying are not shown
            "payments": [PaymentService.serialize(payment) for payment in payments if payment.status not in unpaid],
            # not paid yet : the link to give the customer, and how many Stripe pages were opened without paying
            "paymentLink": PaymentService.payment_link(order) if order.status == "pending" else None,
            "unpaidAttempts": sum(1 for p in payments if p.provider == "stripe" and p.status in [*unpaid, "failed"]),
            "shipment": serialize_shipment(order),
            "carriers": carrier_options(),
            "items": [
                {
                    "productId": str(item.product_id),
                    "name": item.product_name,
                    "quantity": item.quantity,
                    "unitPrice": float(item.unit_price),
                    "total": float(item.unit_price * item.quantity),
                    "components": OrderService._components((item.config_snapshot or {}).get("options"), catalog),
                    "production": OrderService._production(item, line_kinds[item.pk]),
                }
                for item in items
            ],
        }

    @staticmethod
    @transaction.atomic
    def set_status(order_uuid, status):
        if status not in STATUSES:
            raise ValidationError(f"Statut inconnu : {status}")
        order = Order.objects.filter(uuid=order_uuid).first()
        if order is None:
            raise ValidationError("Commande introuvable.")
        previous = order.status
        if status == "cancelled" and previous != "cancelled":
            # what was made or kept for the order goes back to stock
            ProductionService.release_order(order)
        order.status = status
        fields = ["status"]
        if status == "shipped" and not order.shipped_at:
            order.shipped_at = timezone.now()
            fields.append("shipped_at")
        order.save(update_fields=fields)
        if status == "paid":
            # paid outside Stripe (transfer, cash) : the money still shows in the finances
            PaymentService.record_manual(order)
            if previous in ("awaiting_validation", "pending"):
                OrderEmails.after_commit(OrderEmails.confirmation, order.pk)
        return OrderService.detail(order_uuid)

    @staticmethod
    @transaction.atomic
    def validate(order_uuid):
        """Order checked by us : it waits for its payment and the customer gets the payment link."""
        order = OrderService._awaiting(order_uuid, ["awaiting_validation"])
        order.status = "pending"
        order.save(update_fields=["status"])
        OrderEmails.after_commit(OrderEmails.validated, order.pk)
        return OrderService.detail(order_uuid)

    @staticmethod
    @transaction.atomic
    def refuse(order_uuid, message):
        """Order we cannot make : cancelled, and the customer gets our message (why, what he could order instead)."""
        message = (message or "").strip()
        if not message:
            raise ValidationError("Écrivez le message envoyé au client.")
        order = OrderService._awaiting(order_uuid, ["awaiting_validation", "pending"])
        ProductionService.release_order(order)
        order.status = "cancelled"
        order.save(update_fields=["status"])
        OrderEmails.after_commit(OrderEmails.refused, order.pk, message)
        return OrderService.detail(order_uuid)

    @staticmethod
    def _awaiting(order_uuid, statuses):
        order = Order.objects.select_for_update().filter(uuid=order_uuid).first()
        if order is None:
            raise ValidationError("Commande introuvable.")
        if order.status not in statuses:
            raise ValidationError(f"Cette commande est déjà {STATUS_LABELS.get(order.status, order.status)}.")
        return order

    @staticmethod
    def ship(order_uuid, carrier, tracking_number="", tracking_url="", notify=True):
        """Parcel handed to the carrier : the order becomes "shipped" and the customer gets the tracking link.
        Called again to correct the number, with notify to send the e-mail again."""
        order = Order.objects.filter(uuid=order_uuid).first()
        if order is None:
            raise ValidationError("Commande introuvable.")
        if order.status in ("awaiting_validation", "pending", "cancelled"):
            raise ValidationError("Cette commande n'est pas payée : elle ne peut pas être expédiée.")
        if carrier not in CARRIERS:
            raise ValidationError(f"Transporteur inconnu : {carrier}")
        tracking_number, tracking_url = tracking_number.strip(), tracking_url.strip()
        if tracking_url:
            try:
                URLValidator(schemes=["http", "https"])(tracking_url)
            except ValidationError as error:
                raise ValidationError("Le lien de suivi doit être une adresse web (https://...).") from error
        order.carrier, order.tracking_number, order.tracking_url = carrier, tracking_number, tracking_url
        order.shipped_at = order.shipped_at or timezone.now()
        if order.status in ("paid", "processing"):
            order.status = "shipped"
        order.save(update_fields=["carrier", "tracking_number", "tracking_url", "shipped_at", "status"])
        if notify:
            OrderEmails.after_commit(OrderEmails.shipped, order.pk)
        return OrderService.detail(order_uuid)

    @staticmethod
    def _production(item, kind):
        """What the line needs from the workshop (kind : instrument, part or None) and what is linked to it."""
        made = [
            {"kind": "instrument", "id": str(i.uuid), "serialNumber": i.master_part.serial_number,
             "name": i.instrument_model.name, "status": i.status}
            for i in item.instruments.all()
        ] + [
            {"kind": "part", "id": str(p.uuid), "serialNumber": p.serial_number, "name": p.part_model.name,
             "status": p.status}
            for p in item.parts.all()
        ]
        return {"kind": kind, "expected": item.quantity if kind else 0, "made": made}

    @staticmethod
    def _summary(order, item_count=None):
        return {
            "id": str(order.uuid),
            "reference": str(order.uuid)[:8].upper(),
            "status": order.status,
            "createdAt": order.created_at.isoformat(),
            "firstName": order.first_name,
            "lastName": order.last_name,
            "email": order.email,
            "city": order.city,
            "total": float(order.total_price or 0),
            "itemCount": item_count if item_count is not None else (getattr(order, "item_count", None) or 0),
        }

    @staticmethod
    def _catalog(items):
        """Current part models and option values used by the items, read in two queries.
        The snapshot stays the reference : the catalog only adds codes and prices."""
        part_model_ids, option_ids = set(), set()

        def collect(snapshot):
            for component in OrderService._as_list(snapshot):
                if component.get("part_model_id"):
                    part_model_ids.add(component["part_model_id"])
                option_ids.update(option["id"] for option in component.get("options", []) if option.get("id"))
                collect(component.get("snapshot"))

        for item in items:
            collect((item.config_snapshot or {}).get("options"))
        return {
            "part_models": {
                str(pm.uuid): pm for pm in PartModel.objects.select_related("part_type").filter(uuid__in=part_model_ids)
            },
            "options": {str(o.uuid): o for o in PartModelOption.objects.filter(uuid__in=option_ids)},
        }

    @staticmethod
    def _components(snapshot, catalog):
        components = []
        for component in OrderService._as_list(snapshot):
            part_model = catalog["part_models"].get(component.get("part_model_id") or "")
            components.append(
                {
                    "component": component.get("component", ""),
                    "type": component.get("type", ""),
                    "price": float(component["price"]) if component.get("price") not in (None, "") else None,
                    # piece made for this order
                    "partModel": (
                        {
                            "name": component.get("part_model") or (part_model.name if part_model else ""),
                            "code": part_model.code if part_model else "",
                            "partType": part_model.part_type.name if part_model else "",
                            "price": float(part_model.price) if part_model else None,
                        }
                        if component.get("type") == "custom_piece"
                        else None
                    ),
                    "options": [
                        {
                            "option": option.get("name", ""),
                            "value": option.get("value", ""),
                            "code": catalog["options"][option["id"]].code if option.get("id") in catalog["options"] else "",
                            "priceDelta": (
                                float(catalog["options"][option["id"]].price_delta)
                                if option.get("id") in catalog["options"]
                                else None
                            ),
                        }
                        for option in component.get("options", [])
                    ],
                    # product chosen, fixed or configured inside the bundle
                    "product": component.get("name") if component.get("type") != "custom_piece" else None,
                    "components": OrderService._components(component.get("snapshot"), catalog),
                }
            )
        return components

    @staticmethod
    def _as_list(snapshot):
        if not snapshot:
            return []
        return [c for c in (snapshot if isinstance(snapshot, list) else [snapshot]) if isinstance(c, dict)]

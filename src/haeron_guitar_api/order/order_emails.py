"""E-mails sent as the order moves on : received (to the customer, and to us to validate it), validated with the
payment link or refused with our message, payment confirmed, parcel shipped.
Each one links to the order page of the shop, which shows the status and the parcel tracking.
An e-mail never blocks the order : a failure is logged and the payment or the shipment stays recorded."""

import logging
from zoneinfo import ZoneInfo

from decouple import config
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Prefetch
from django.utils import timezone
from django.utils.html import escape

from ..models import Order, OrderItem
from .item_summary import summarize
from .shipping import CARRIERS, tracking_link

logger = logging.getLogger(__name__)

SHOP_URL = config("SHOP_URL", default="http://localhost:3000").rstrip("/")

COUNTRIES = {"FR": "France", "BE": "Belgique", "CH": "Suisse", "LU": "Luxembourg", "DE": "Allemagne",
             "ES": "Espagne", "IT": "Italie", "GB": "Royaume-Uni"}


def order_link(order):
    return f"{SHOP_URL}/commande/{order.uuid}"


def payment_link(order):
    """The order page of the shop, which opens a new Stripe page right away (a Stripe page expires, this link does not)."""
    return f"{order_link(order)}?payer=1"


def _terms_line(order):
    """The CGV accepted at checkout, sent with the confirmation so the customer keeps them."""
    if not order.terms_accepted_at:
        return f"Conditions générales de vente : {SHOP_URL}/cgv"
    # French time for the customer (the server works in UTC)
    day = timezone.localtime(order.terms_accepted_at, ZoneInfo("Europe/Paris")).strftime("%d/%m/%Y à %H:%M")
    return f"Conditions générales de vente acceptées le {day} : {SHOP_URL}/cgv"


def _euros(amount):
    return f"{amount:.2f}".replace(".", ",") + " €"


def _button(label, url):
    return (
        f'<p style="margin:28px 0"><a href="{escape(url)}" style="display:inline-block;padding:12px 26px;'
        f'background:#111;color:#fff;border-radius:999px;text-decoration:none;font-weight:600">{escape(label)}</a></p>'
    )


def _layout(title, body):
    return (
        '<div style="background:#f4f2ef;padding:32px 12px;font-family:Helvetica,Arial,sans-serif;color:#111">'
        '<div style="max-width:560px;margin:0 auto;background:#fff;border-radius:16px;padding:32px">'
        '<p style="margin:0 0 24px;font-size:12px;letter-spacing:.25em;text-transform:uppercase;color:#888">Haeron Guitar</p>'
        f'<h1 style="margin:0 0 16px;font-size:24px;font-weight:600">{escape(title)}</h1>'
        f"{body}"
        '<p style="margin:32px 0 0;font-size:14px;color:#666">À bientôt,<br>L\'équipe Haeron Guitar</p>'
        "</div></div>"
    )


class OrderEmails:
    @staticmethod
    def after_commit(send, order_id, *args):
        """Sends once the change is saved (an e-mail about a rolled back payment would be wrong)."""
        transaction.on_commit(lambda: OrderEmails._safely(send, order_id, *args))

    @staticmethod
    def _safely(send, order_id, *args):
        order = (
            Order.objects.prefetch_related(Prefetch("order_items", queryset=OrderItem.objects.order_by("pk")))
            .filter(pk=order_id)
            .first()
        )
        if order is None or not order.email:
            return
        try:
            send(order, *args)
        except Exception:  # SMTP down, bad address... : the order itself is fine
            logger.exception("E-mail %s of order %s not sent", send.__name__, order.uuid)

    @staticmethod
    def _greeting(order):
        return f"Bonjour {order.first_name}" if order.first_name else "Bonjour"

    @staticmethod
    def _reference(order):
        return str(order.uuid)[:8].upper()

    @staticmethod
    def _address(order):
        address = [
            f"{order.first_name} {order.last_name}".strip(),
            order.address,
            f"{order.postal_code} {order.city}".strip(),
            COUNTRIES.get(order.country, order.country),
        ]
        return [line for line in address if line]

    @staticmethod
    def _items_text(order):
        lines = []
        for item in order.order_items.all():
            quantity = f" × {item.quantity}" if item.quantity > 1 else ""
            lines.append(f"- {item.product_name}{quantity} : {_euros(item.unit_price * item.quantity)}")
            lines += [f"    {line}" for line in summarize((item.config_snapshot or {}).get("options"))]
        return "\n".join(lines) + f"\nTotal : {_euros(order.total_price or 0)}"

    @staticmethod
    def _items_table(order):
        rows = "".join(
            '<tr><td style="padding:12px 0;border-top:1px solid #eee;vertical-align:top">'
            f'<strong>{escape(item.product_name)}</strong>'
            + (f' <span style="color:#888">× {item.quantity}</span>' if item.quantity > 1 else "")
            + "".join(
                f'<div style="font-size:13px;color:#666;margin-top:4px">{escape(line)}</div>'
                for line in summarize((item.config_snapshot or {}).get("options"))
            )
            + '</td><td style="padding:12px 0 12px 16px;border-top:1px solid #eee;vertical-align:top;text-align:right;'
            f'white-space:nowrap">{_euros(item.unit_price * item.quantity)}</td></tr>'
            for item in order.order_items.all()
        )
        total = _euros(order.total_price or 0)
        return (
            f'<table style="width:100%;border-collapse:collapse;margin-top:24px;font-size:15px">{rows}'
            '<tr><td style="padding:12px 0;border-top:2px solid #111"><strong>Total</strong></td>'
            f'<td style="padding:12px 0;border-top:2px solid #111;text-align:right"><strong>{total}</strong></td></tr></table>'
        )

    @staticmethod
    def received(order):
        """Order placed : we check it before the customer pays, he gets the payment link once it is validated."""
        reference = OrderEmails._reference(order)
        greeting = OrderEmails._greeting(order)
        link = order_link(order)
        text = (
            f"{greeting},\n\n"
            f"Merci, nous avons bien reçu votre commande {reference}.\n\n"
            "Chaque guitare est fabriquée à la main : nous vérifions votre configuration avant de la lancer. "
            "Dès qu'elle est validée, nous vous envoyons par e-mail le lien pour la payer. "
            "Vous ne payez rien avant cette validation.\n\n"
            f"Commande {reference}\n{OrderEmails._items_text(order)}\n\n"
            f"Suivre votre commande : {link}\n\nHaeron Guitar"
        )
        html = _layout(
            "Commande reçue",
            f"<p>{escape(greeting)},</p>"
            f"<p>Merci, nous avons bien reçu votre commande <strong>{reference}</strong>.</p>"
            "<p>Chaque guitare est fabriquée à la main : nous vérifions votre configuration avant de la lancer. "
            "Dès qu'elle est validée, nous vous envoyons par e-mail le lien pour la payer. "
            "Vous ne payez rien avant cette validation.</p>"
            + OrderEmails._items_table(order) + _button("Voir ma commande", link),
        )
        send_mail(f"Haeron Guitar : commande {reference} reçue", text, settings.DEFAULT_FROM_EMAIL, [order.email],
                  html_message=html)
        logger.info("Receipt of order %s sent", reference)

    @staticmethod
    def to_validate(order):
        """To us (ORDERS_NOTIFY_EMAIL) : a new order to validate or refuse in the back-office."""
        if not settings.ORDERS_NOTIFY_EMAIL:
            return
        reference = OrderEmails._reference(order)
        link = f"{settings.BACKOFFICE_URL}/commandes/{order.uuid}"
        contact = [order.email, order.phone, *OrderEmails._address(order)]
        contact = [line for line in contact if line]
        partner = f"Code partenaire : {order.partner_code} (-{_euros(order.discount_amount)})\n" if order.partner_code else ""
        text = (
            f"Nouvelle commande {reference} à valider.\n\n"
            + "\n".join(contact) + "\n\n"
            f"{OrderEmails._items_text(order)}\n{partner}\n"
            f"Valider ou refuser : {link}\n"
        )
        html = (
            f"<p>Nouvelle commande <strong>{reference}</strong> à valider.</p>"
            f'<p style="line-height:1.5">{"<br>".join(escape(line) for line in contact)}</p>'
            + OrderEmails._items_table(order)
            + (f"<p>{escape(partner)}</p>" if partner else "")
            + _button("Valider ou refuser", link)
        )
        # several addresses : separated by commas
        send_mail(f"Commande {reference} à valider · {_euros(order.total_price or 0)}", text, settings.DEFAULT_FROM_EMAIL,
                  [address.strip() for address in settings.ORDERS_NOTIFY_EMAIL.split(",")], html_message=html)
        logger.info("Order %s sent to validation", reference)

    @staticmethod
    def validated(order):
        """Order validated by us : the link to pay it."""
        reference = OrderEmails._reference(order)
        greeting = OrderEmails._greeting(order)
        total = _euros(order.total_price or 0)
        link = payment_link(order)
        text = (
            f"{greeting},\n\n"
            f"Bonne nouvelle : nous avons validé votre commande {reference}.\n"
            f"Vous pouvez la payer ({total}) en suivant ce lien :\n\n{link}\n\n"
            "Le paiement est sécurisé par Stripe. Nous lançons la fabrication dès sa réception.\n\n"
            f"Commande {reference}\n{OrderEmails._items_text(order)}\n\nHaeron Guitar"
        )
        html = _layout(
            "Votre commande est validée",
            f"<p>{escape(greeting)},</p>"
            f"<p>Bonne nouvelle : nous avons validé votre commande <strong>{reference}</strong>. "
            "Vous pouvez maintenant la payer.</p>"
            + _button(f"Payer ma commande · {total}", link)
            + '<p style="font-size:14px;color:#666">Le paiement est sécurisé par Stripe. '
            "Nous lançons la fabrication dès sa réception.</p>"
            + OrderEmails._items_table(order),
        )
        send_mail(f"Haeron Guitar : votre commande {reference} est validée", text, settings.DEFAULT_FROM_EMAIL,
                  [order.email], html_message=html)
        logger.info("Payment link of order %s sent", reference)

    @staticmethod
    def refused(order, message):
        """Order we cannot make : our own message, written in the back-office."""
        reference = OrderEmails._reference(order)
        greeting = OrderEmails._greeting(order)
        text = f"{greeting},\n\n{message}\n\nCommande {reference}\n\nL'équipe Haeron Guitar"
        paragraphs = "".join(
            f'<p style="line-height:1.5">{"<br>".join(escape(line) for line in block.splitlines())}</p>'
            for block in message.split("\n\n") if block.strip()
        )
        html = _layout(f"Votre commande {reference}", f"<p>{escape(greeting)},</p>{paragraphs}")
        send_mail(f"Haeron Guitar : votre commande {reference}", text, settings.DEFAULT_FROM_EMAIL, [order.email],
                  html_message=html)
        logger.info("Refusal of order %s sent", reference)

    @staticmethod
    def confirmation(order):
        """Order paid (Stripe, or recorded by hand in the back-office) : what was ordered and where it goes."""
        reference = OrderEmails._reference(order)
        greeting = OrderEmails._greeting(order)
        total = _euros(order.total_price or 0)
        link = order_link(order)
        address = OrderEmails._address(order)
        text = (
            f"{greeting},\n\n"
            f"Merci pour votre commande ! Nous avons bien reçu votre paiement de {total}.\n\n"
            f"Commande {reference}\n{OrderEmails._items_text(order)}\n\n"
            "Livraison :\n" + "\n".join(address) + "\n\n"
            "Nous préparons votre commande et vous écrirons dès qu'elle sera expédiée, avec le numéro de suivi du colis.\n"
            f"Suivre votre commande : {link}\n\n"
            f"{_terms_line(order)}\n\n"
            "Haeron Guitar"
        )

        html = _layout(
            "Merci pour votre commande !",
            f"<p>{escape(greeting)},</p>"
            f"<p>Nous avons bien reçu votre paiement. Votre commande <strong>{reference}</strong> est confirmée.</p>"
            + OrderEmails._items_table(order)
            + '<p style="margin:24px 0 4px;font-size:12px;letter-spacing:.2em;text-transform:uppercase;color:#888">Livraison</p>'
            f'<p style="margin:0;line-height:1.5">{"<br>".join(escape(line) for line in address)}</p>'
            "<p>Nous préparons votre commande et vous écrirons dès qu'elle sera expédiée, "
            "avec le numéro de suivi du colis.</p>" + _button("Suivre ma commande", link)
            + f'<p style="font-size:12px;color:#888">{escape(_terms_line(order))}</p>',
        )
        send_mail(f"Haeron Guitar : commande {reference} confirmée", text, settings.DEFAULT_FROM_EMAIL, [order.email],
                  html_message=html)
        logger.info("Confirmation of order %s sent", reference)

    @staticmethod
    def shipped(order):
        """Parcel handed to the carrier : its number and the link to follow it."""
        reference = OrderEmails._reference(order)
        greeting = OrderEmails._greeting(order)
        carrier = CARRIERS.get(order.carrier, ("", ""))[0] if order.carrier not in ("", "other") else ""
        tracking = tracking_link(order)
        link = order_link(order)

        parcel = []
        if carrier:
            parcel.append(f"Transporteur : {carrier}")
        if order.tracking_number:
            parcel.append(f"Numéro de suivi : {order.tracking_number}")
        text = (
            f"{greeting},\n\n"
            f"Bonne nouvelle : votre commande {reference} est expédiée.\n\n"
            + ("\n".join(parcel) + "\n" if parcel else "")
            + (f"Suivre le colis : {tracking}\n" if tracking else "")
            + f"Votre commande : {link}\n\nHaeron Guitar"
        )
        html = _layout(
            "Votre commande est expédiée",
            f"<p>{escape(greeting)},</p>"
            f"<p>Bonne nouvelle : votre commande <strong>{reference}</strong> a quitté notre atelier.</p>"
            + (
                '<p style="margin:20px 0;padding:16px;background:#f7f7f7;border-radius:12px;line-height:1.6">'
                + "<br>".join(escape(line) for line in parcel)
                + "</p>"
                if parcel
                else ""
            )
            + (_button("Suivre mon colis", tracking) + f'<p style="font-size:14px"><a href="{escape(link)}" '
               'style="color:#111">Voir ma commande</a></p>' if tracking else _button("Voir ma commande", link)),
        )
        send_mail(f"Haeron Guitar : votre commande {reference} est expédiée", text, settings.DEFAULT_FROM_EMAIL,
                  [order.email], html_message=html)
        logger.info("Shipping e-mail of order %s sent", reference)

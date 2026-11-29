# fictitious prices in euros, to be replaced by the real ones
PRICES = {
    "product": 800,  # assembly, electronics, hardware
    "part_models": {
        "BSSTR": 900, "BSALP": 750,
        "BISTR": 700, "BIALP": 600,
        "NORG": 450, "NALP": 380,
        "FBORG": 180, "FBALP": 150,
        "MCORG": 120, "MCALP": 100,
    },
    # option -> value code -> price delta, for every piece
    "options": {
        "material": {"aluminium": 250},
        "finish": {"painted": 150},
        "wood_essence": {"walnut": 120, "maple": 80},
        "post_treatment": {"chrome": 200, "anodised": 150, "polished": 100},
    },
    # mic plate treatments are cheaper than the body ones
    "mic_plate_options": {
        "post_treatment": {"chrome": 60, "polished": 40},
    },
}


def _set_price_if_zero(instance, field, price):
    if price and not getattr(instance, field):
        setattr(instance, field, price)
        instance.save(update_fields=[field])


def handle_starlight_product():
    """Configurable Starlight sold on the website.

    Need handle_common and handle_starlight to be run before (part models).
    Can be run again on an existing database : everything is get_or_create.
    Prices are fictitious (see PRICES) : they are only written where the price is still 0,
    so a price changed by hand is never overwritten.

    Pieces and options :
    - neck : model only
    - fingerboard : radius 10 or 12
    - mic_plate : post_treatment chrome, polished or raw
    - body_sup / body_inf : material wood or aluminium, then finish painted or raw
        - painted (wood or aluminium) -> color red, blue, green or black
        - wood + raw -> wood_essence walnut, maple or pine
        - aluminium + raw -> post_treatment chrome, anodised or polished
    """
    import haeron_guitar_api.models as myModels

    guitar_starlight = myModels.InstrumentModel.objects.get(name="guitar_starlight")
    bundle_dynamique, _ = myModels.ProductType.objects.get_or_create(code="bundle_dynamique")

    # schema + product sold on the website
    starlight_schema, _ = myModels.ProductSchema.objects.get_or_create(
        code="starlight_custom", defaults={"name": "Starlight custom"}
    )
    product, _ = myModels.Product.objects.get_or_create(
        name="Starlight",
        product_schema=starlight_schema,
        defaults={"price": 0, "product_type": bundle_dynamique, "instrument_model": guitar_starlight},
    )
    _set_price_if_zero(product, "price", PRICES["product"])
    # shop display, paths served by the front
    if not product.model_3d or not product.image:
        product.model_3d = product.model_3d or "/models/starlight.glb"
        product.image = product.image or "/images/Photo_guitar_electrique_aluminium_haeron_guitar_model_starlight_chrome_partie_droite.JPG"
        product.save(update_fields=["model_3d", "image"])

    def option(name):
        result, _ = myModels.Option.objects.get_or_create(name=name)
        return result

    radius = option("radius")
    material = option("material")
    finish = option("finish")
    color = option("color")
    wood_essence = option("wood_essence")
    post_treatment = option("post_treatment")

    # option -> codes of the values, for each piece
    body_options = {
        material: ["wood", "aluminium"],
        finish: ["painted", "raw"],
        color: ["color_red", "color_blue", "color_green", "color_black"],
        wood_essence: ["walnut", "maple", "pine"],
        post_treatment: ["chrome", "anodised", "polished"],
    }
    pieces = {
        "body_sup": {"part_models": [ "BSALP"], "options": body_options},
        "body_inf": {"part_models": [ "BIALP"], "options": body_options},
        "neck": {"part_models": [ "NALP"], "options": {}},
        "fingerboard": {"part_models": [ "FBALP"], "options": {radius: ["radius_10", "radius_12"]}},
        "mic_plate": {"part_models": [ "MCALP"], "options": {post_treatment: ["chrome", "polished", "raw"]}},
    }

    for key, piece in pieces.items():
        component = myModels.ProductComponent.objects.filter(key=key, product_schemas=starlight_schema).first()
        if not component:
            component = myModels.ProductComponent.objects.create(key=key, source_type="custom_piece")
            component.product_schemas.add(starlight_schema)

        for code in piece["part_models"]:
            part_model = myModels.PartModel.objects.get(code=code)
            _set_price_if_zero(part_model, "price", PRICES["part_models"].get(code))
            option_prices = PRICES["mic_plate_options"] if key == "mic_plate" else PRICES["options"]
            myModels.ComponentCompatibility.objects.get_or_create(
                instrument_model=guitar_starlight, part_model=part_model, component=component
            )

            values = {}
            for piece_option, codes in piece["options"].items():
                for value_code in codes:
                    values[value_code], _ = myModels.PartModelOption.objects.get_or_create(
                        part_model=part_model, option=piece_option, code=value_code, defaults={"name": value_code}
                    )
                    _set_price_if_zero(
                        values[value_code], "price_delta", option_prices.get(piece_option.name, {}).get(value_code)
                    )

            if piece["options"] is body_options:
                _body_rules(myModels, component, part_model, values, material, finish, color, wood_essence, post_treatment)


def _body_rules(myModels, component, part_model, values, material, finish, color, wood_essence, post_treatment):
    """A result without value means the option must not be chosen (the front hides it)."""

    rules = [
        # (name, condition option, condition value, option not available)
        ("raw -> no color", finish, "raw", color),
        ("aluminium -> no wood essence", material, "aluminium", wood_essence),
        ("painted -> no wood essence", finish, "painted", wood_essence),
        ("wood -> no post treatment", material, "wood", post_treatment),
        ("painted -> no post treatment", finish, "painted", post_treatment),
    ]

    for name, condition_option, condition_value, forbidden_option in rules:
        rule, created = myModels.ConfigurationRule.objects.get_or_create(
            name=f"{component.key} {part_model.code} : {name}", target_part_model=part_model
        )
        if not created:
            continue

        condition = myModels.ConfigurationCondition.objects.create(
            rule=rule, source_component=component, source_option=condition_option, operator="eq"
        )
        condition.compare_values.add(myModels.SelectableValue.objects.create(part_model_option=values[condition_value]))

        myModels.ConfigurationResult.objects.create(rule=rule, target_component=component, target_option=forbidden_option)

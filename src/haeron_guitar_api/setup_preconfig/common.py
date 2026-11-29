def handle_common():
    import haeron_guitar_api.models as myModels
    # Usine part

    factory_loupian =  myModels.Factory.objects.create(name= "loupian", code="34L")
    serial_counter = myModels.SerialCounter.objects.create(factory=factory_loupian, year="2026")

    # product type
    bundle_dynamique = myModels.ProductType.objects.create(code= "bundle_dynamique")
    bundle_static = myModels.ProductType.objects.create(code="bundle_static")
    simple_product = myModels.ProductType.objects.create(code="simple_product")
    custom_piece = myModels.ProductType.objects.create(code="custom_piece")


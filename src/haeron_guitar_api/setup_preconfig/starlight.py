
import uuid


def handle_starlight():
    import haeron_guitar_api.models as myModels
    from haeron_guitar_api.partModel.part_model_service import PartModelService
    from haeron_guitar_api.partModel.part_model_dto import CreatePartModelDTO
    from haeron_guitar_api.engraving_template.egraving_template_service import EngravingTemplateService

    from haeron_guitar_api.partBatch.partBatch_service import PartBatchService

    factory_loupian = myModels.Factory.objects.get(code="34L")

    # instrument
    electric_guitar = myModels.InstrumentType.objects.create(name = "electric guitar", code="EG")

    #instrument model
    guitar_starlight = myModels.InstrumentModel.objects.create(name = "guitar_starlight", instrument_type = electric_guitar)

    #partType
    neck_part = myModels.PartType.objects.create(name="neck", code = "NCK")
    body_sup = myModels.PartType.objects.create(name="body_sup", code = "BYSUP")
    body_inf = myModels.PartType.objects.create(name="body_inf", code = "BYINF")
    fingerboard = myModels.PartType.objects.create(name="fingerboard", code = "FGRB")
    mic_plate = myModels.PartType.objects.create(name= "mic_plate", code="PLTMC")

    #partModel
    # user service to create the Vault key
    neck_origin = PartModelService.create(CreatePartModelDTO(name="neck_origin", code = "NORG", part_type_id=neck_part.uuid))
    fingerboard_origin = PartModelService.create(CreatePartModelDTO(name="fingerboard_origin", code = "FBORG", part_type_id=fingerboard.uuid))
    mic_plate_origin = PartModelService.create(CreatePartModelDTO(name="mic_plate_origin", code = "MCORG", part_type_id=mic_plate.uuid))

    body_sup_startlight = PartModelService.create(CreatePartModelDTO(name="body_sup_starlight", code = "BSSTR", part_type_id=body_sup.uuid))
    body_inf_startlight = PartModelService.create(CreatePartModelDTO(name="body_inf_starlight", code = "BISTR", part_type_id=body_inf.uuid))


    # engraing table for serial number.
    # caution mark_type can only be serial_number ou security, can find this info on models EngravingTemplate.
    engraving_template_neck_origin = EngravingTemplateService.create(name="Serial Number - Neck_origin", mark_type="serial_number", location="neck base right side outside",lightburn_project_path="C:\\lightburn_projects\\neck_serial.lbrn2",
    variable_columns=["serial_number"], part_model_uuid= neck_origin.uuid  )
    engraving_template_fingerboard_origin = EngravingTemplateService.create(name="Serial Number - fingerboard_origin", mark_type="serial_number", location="neck base right side outside",lightburn_project_path="C:\\lightburn_projects\\neck_serial.lbrn2",
    variable_columns=["serial_number"], part_model_uuid= fingerboard_origin.uuid  )
    engraving_template_mic_plate_origin = EngravingTemplateService.create(name="Serial Number - mic_plate_origin", mark_type="serial_number", location="neck base right side outside",lightburn_project_path="C:\\lightburn_projects\\neck_serial.lbrn2",
    variable_columns=["serial_number"], part_model_uuid= mic_plate_origin.uuid  )
    engraving_template_body_sup_starlight = EngravingTemplateService.create(name="Serial Number - body_sup_starlight", mark_type="serial_number", location="neck base right side outside",lightburn_project_path="C:\\lightburn_projects\\neck_serial.lbrn2",
    variable_columns=["serial_number"], part_model_uuid= body_sup_startlight.uuid  )
    engraving_template_body_inf_starlight = EngravingTemplateService.create(name="Serial Number - body_inf_starlight", mark_type="serial_number", location="neck base right side outside",lightburn_project_path="C:\\lightburn_projects\\neck_serial.lbrn2",
    variable_columns=["serial_number"], part_model_uuid= body_inf_startlight.uuid  )



    # part Batch
    # user service to creer vault key
    part_batch_neck_origin = PartBatchService.create(neck_origin.uuid,name="origin_01", code="ORG01" ) 
    part_batch_fingerboard_origin = PartBatchService.create(fingerboard_origin.uuid,name="origin_01", code="ORG01" ) 
    part_batch_mic_plate_origin = PartBatchService.create(mic_plate_origin.uuid,name="origin_01", code="ORG01" ) 
    part_batch_body_sup_starlight = PartBatchService.create(body_sup_startlight.uuid,name="starlight_01", code="STR01" ) 
    part_batch_body_inf_starlight = PartBatchService.create(body_inf_startlight.uuid,name="starlight_01", code="STR01" ) 
    
    

    neck_alpha = PartModelService.create(CreatePartModelDTO(name="neck_alpha", code = "NALP", part_type_id=neck_part.uuid))
    fingerboard_alpha = PartModelService.create(CreatePartModelDTO(name="fingerboard_alpha", code = "FBALP", part_type_id=fingerboard.uuid))
    mic_plate_alpha = PartModelService.create(CreatePartModelDTO(name="mic_plate_alpha", code = "MCALP", part_type_id=mic_plate.uuid))

    body_sup_alpha = PartModelService.create(CreatePartModelDTO(name="body_sup_alpha", code = "BSALP", part_type_id=body_sup.uuid))
    body_inf_alpha = PartModelService.create(CreatePartModelDTO(name="body_inf_alpha", code = "BIALP", part_type_id=body_inf.uuid))

    
    part_batch_neck_alpha= PartBatchService.create(neck_alpha.uuid,name="alpha_01", code="ALPHA" ) 
    part_batch_fingerboard_alpha = PartBatchService.create(fingerboard_alpha.uuid,name="alpha_01", code="ALPHA" ) 
    part_batch_mic_plate_alpha = PartBatchService.create(mic_plate_alpha.uuid,name="alpha_01", code="ALPHA" ) 
    part_batch_body_sup_alpha = PartBatchService.create(body_sup_alpha.uuid,name="alpha_01", code="ALPHA" ) 
    part_batch_body_inf_alpha = PartBatchService.create(body_inf_alpha.uuid,name="alpha_01", code="ALPHA" ) 

    #options
    # fingerBoard 
    radius_option = myModels.Option.objects.create(name="radius")

    #body_sup_starlight and body_inf
    material_option = myModels.Option.objects.create(name="material")
    color_option = myModels.Option.objects.create(name="color")
    essence_option = myModels.Option.objects.create(name="wood_essence")
    post_treatment_option = myModels.Option.objects.create(name= "post_treatment") 


    # part_model_option
    #neck origin there are no option

    #radius option
    radius_value_10 = myModels.PartModelOption.objects.create(name="radius_10", code="radius_10", part_model = fingerboard_origin, option=radius_option)
    radius_value_12 = myModels.PartModelOption.objects.create(name="radius_12", code="radius_12", part_model = fingerboard_origin, option = radius_option)

    #color option and body_sup
    color_blue_sup = myModels.PartModelOption.objects.create(name="color_blue", code= "color_blue", part_model= body_sup_startlight, option=color_option)
    color_red_sup = myModels.PartModelOption.objects.create(name="color_red", code= "color_red", part_model= body_sup_startlight, option = color_option)
    color_black_sup = myModels.PartModelOption.objects.create(name="color_black", code= "color_black", part_model= body_sup_startlight, option = color_option)

    # color option and body_inf
    color_blue_inf = myModels.PartModelOption.objects.create(name="color_blue", code= "color_blue", part_model= body_inf_startlight, option = color_option)
    color_red_inf = myModels.PartModelOption.objects.create(name="color_red", code= "color_red", part_model= body_inf_startlight, option = color_option)
    color_black_inf = myModels.PartModelOption.objects.create(name="color_black", code= "color_black", part_model= body_inf_startlight, option = color_option)

    # material_option
    material_wood_inf = myModels.PartModelOption.objects.create(name="wood", code="wood", part_model=body_inf_startlight, option=material_option)
    material_aluminium_inf = myModels.PartModelOption.objects.create(name="aluminium", code="aluminium", part_model=body_inf_startlight, option=material_option)

    material_wood_sup = myModels.PartModelOption.objects.create(name="wood", code="wood", part_model=body_sup_startlight, option=material_option)
    material_aluminium_sup = myModels.PartModelOption.objects.create(name="aluminium", code="aluminium", part_model=body_sup_startlight, option=material_option)

    # post treatrment option
    chrome_inf = myModels.PartModelOption.objects.create(name="chrome", code= "chrome", part_model= body_inf_startlight, option = post_treatment_option)
    anodised_inf = myModels.PartModelOption.objects.create(name="anodised", code= "anodised", part_model= body_inf_startlight, option = post_treatment_option)
    polished_inf = myModels.PartModelOption.objects.create(name="polished", code= "polished", part_model= body_inf_startlight, option = post_treatment_option)

    chrome_sup = myModels.PartModelOption.objects.create(name="chrome", code= "chrome", part_model= body_sup_startlight, option = post_treatment_option)
    anodised_sup = myModels.PartModelOption.objects.create(name="anodised", code= "anodised", part_model= body_sup_startlight, option = post_treatment_option)
    polished_sup = myModels.PartModelOption.objects.create(name="polished", code= "polished", part_model= body_sup_startlight, option = post_treatment_option)
    # TODO - system de vente


    # TODO -  Rules 
    #Compatibilities


    # FIXME - remove part creation 
    from haeron_guitar_api.part.part_service import PartService
    from haeron_guitar_api.part.part_dto import CreatePartDTO
    from provisionning_agent.verification_dto import OptionDTO, PartOptionSelectionDTO
    from dataclasses import asdict

    post_treatment_option_dto = OptionDTO(uuid=str(post_treatment_option.uuid), name=post_treatment_option.name, description= post_treatment_option.description, category=post_treatment_option.category)
    material_option_dto = OptionDTO(uuid=str(material_option.uuid), name=material_option.name, category=material_option.category, description=material_option.description)

    chrome_part_sup_option = PartOptionSelectionDTO(uuid=str(chrome_sup.uuid), option=post_treatment_option_dto, value=chrome_sup.name)
    chrome_part_sup_option = PartOptionSelectionDTO(uuid=str(chrome_sup.uuid), option=post_treatment_option_dto, value=chrome_sup.name)
    wood_part_inf_option = PartOptionSelectionDTO(uuid=str(material_wood_inf.uuid), option=material_option_dto, value=material_wood_inf.name)
    production_snapshot = {"options": [asdict(chrome_part_sup_option)]}


    part_test_01 = PartService.create(CreatePartDTO(factory_id=factory_loupian.uuid, instrument_type_id=electric_guitar.uuid, part_model_id=neck_alpha.uuid))
    # part_test_02 = PartService.create(CreatePartDTO(factory_id=factory_loupian.uuid, instrument_type_id=electric_guitar.uuid, part_model_id=neck_origin.uuid))
    # part_test_03 = PartService.create(CreatePartDTO(factory_id=factory_loupian.uuid, instrument_type_id=electric_guitar.uuid, part_model_id=neck_origin.uuid))


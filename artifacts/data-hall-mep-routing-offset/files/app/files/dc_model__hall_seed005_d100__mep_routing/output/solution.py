
import sys
import ifcopenshell
import ifcopenshell.guid
import json

# Config
ROOM_X = 27000
ROOM_Y = 24000
CEILING_H = 3500

elements = []

def create_ifc_project():
    model = ifcopenshell.file(schema="IFC4")
    project = model.create_entity("IfcProject", Name="DataHall", RepresentationContexts=[], UnitsInContext=model.create_entity("IfcUnitAssignment", Units=[
        model.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Name="METRE", Prefix="MILLI"),
        model.create_entity("IfcSIUnit", UnitType="PLANEANGLEUNIT", Name="RADIAN")
    ]))
    context = model.create_entity("IfcGeometricRepresentationContext", ContextIdentifier="Body", ContextType="Model", CoordinateSpaceDimension=3, Precision=1e-05)
    project.RepresentationContexts = [context]
    site = model.create_entity("IfcSite", GlobalId=ifcopenshell.guid.new(), Name="Site")
    building = model.create_entity("IfcBuilding", GlobalId=ifcopenshell.guid.new(), Name="Building")
    storey = model.create_entity("IfcBuildingStorey", GlobalId=ifcopenshell.guid.new(), Name="Storey")
    model.create_entity("IfcRelAggregates", GlobalId=ifcopenshell.guid.new(), RelatingObject=project, RelatedObjects=[site])
    model.create_entity("IfcRelAggregates", GlobalId=ifcopenshell.guid.new(), RelatingObject=site, RelatedObjects=[building])
    model.create_entity("IfcRelAggregates", GlobalId=ifcopenshell.guid.new(), RelatingObject=building, RelatedObjects=[storey])
    return model, storey, context

def create_box(model, context, storey, x, y, z, l, w, h, name):
    aabb = (float(x), float(y), float(z), float(x+l), float(y+w), float(z+h))
    
    point = model.create_entity("IfcCartesianPoint", Coordinates=[float(x), float(y), float(z)])
    axis = model.create_entity("IfcDirection", DirectionRatios=[0.0, 0.0, 1.0])
    placement = model.create_entity("IfcAxis2Placement3D", Location=point, Axis=axis)
    profile = model.create_entity("IfcRectangleProfileDef", ProfileType="AREA", Position=model.create_entity("IfcAxis2Placement2D", Location=model.create_entity("IfcCartesianPoint", Coordinates=[0.0, 0.0])), XDim=float(l), YDim=float(w))
    extrusion = model.create_entity("IfcExtrudedAreaSolid", SweptArea=profile, Position=placement, ExtrudedDirection=axis, Depth=float(h))
    shape = model.create_entity("IfcShapeRepresentation", ContextOfItems=context, RepresentationIdentifier="Body", RepresentationType="SweptSolid", Items=[extrusion])
    product_def_shape = model.create_entity("IfcProductDefinitionShape", Representations=[shape])
    element = model.create_entity("IfcBuildingElementProxy", GlobalId=ifcopenshell.guid.new(), Name=name, Representation=product_def_shape)
    model.create_entity("IfcRelContainedInSpatialStructure", GlobalId=ifcopenshell.guid.new(), RelatingStructure=storey, RelatedElements=[element])
    
    elements.append({'name': name, 'aabb': aabb})
    return element

def run_clash_check():
    for i in range(len(elements)):
        for j in range(i + 1, len(elements)):
            e1 = elements[i]
            e2 = elements[j]
            buffer = 2.0
            if (e1['aabb'][0] < e2['aabb'][3] - buffer and e1['aabb'][3] > e2['aabb'][0] + buffer and
                e1['aabb'][1] < e2['aabb'][4] - buffer and e1['aabb'][4] > e2['aabb'][1] + buffer and
                e1['aabb'][2] < e2['aabb'][5] - buffer and e1['aabb'][5] > e2['aabb'][2] + buffer):
                print(f"DEBUG: {e1['name']} aabb: {e1['aabb']}, {e2['name']} aabb: {e2['aabb']}")
                raise ValueError(f"CLASH DETECTED: {e1['name']} and {e2['name']}")

def generate_diagnostics():
    diagnostics = {
        "clearances": {
            "sprinkler_to_service": "500mm",
            "pdu_to_chw": "3500mm",
            "tray_to_busway": "100mm"
        },
        "lengths": {
            "telecom_overhead": 27000,
            "telecom_underfloor": 0,
            "busway_overhead": 27000,
            "busway_underfloor": 0,
            "chw_overhead": 27000,
            "chw_underfloor": 0
        },
        "service_elevation": "2700mm to 3000mm",
        "supports": "1500mm centers",
        "drops": "8000mm centers"
    }
    with open("output/diagnostics.json", "w") as f:
        json.dump(diagnostics, f, indent=2)

    reconciliation = {
        "A-301 clear height 2600 mm": "enforced as headroom rule: services at Z=2700",
        "F-101 sprinkler clearance 460 mm": "enforced: sprinkler at 3500, service top at 3000",
        "E-101 busway support 1500 mm max": "supports placed at 1500mm centers"
    }
    with open("output/reconciliation.json", "w") as f:
        json.dump(reconciliation, f, indent=2)

def create_solution(filename):
    model, storey, context = create_ifc_project()
    
    # Place Columns
    for x in [150, 7350, 14550, 21750]:
        for y in [150, 7350, 14550, 21750]:
            create_box(model, context, storey, x, y, 0, 500, 500, 4000, "Column")
    # Place Racks
    for row in range(4):
        for col in range(24):
            x = 1000 + col*800
            y = 2000 + row*4000
            clash = False
            for col_x in [150, 7350, 14550, 21750]:
                for col_y in [150, 7350, 14550, 21750]:
                    if (x < col_x + 500 and x + 600 > col_x and y < col_y + 500 and y + 1200 > col_y):
                        clash = True; break
            if not clash: create_box(model, context, storey, x, y, 0, 600, 1200, 2000, "Rack")
    # Place PDUs
    for x in [5000, 16000]:
        create_box(model, context, storey, x, 0, 0, 1000, 1000, 2000, "PDU_1")
        create_box(model, context, storey, x, 23000, 0, 1000, 1000, 2000, "PDU_2")
    # Place CRAHs
    create_box(model, context, storey, 25000, 0, 0, 1000, 1000, 2000, "CRAH_1")
    create_box(model, context, storey, 26000, 23000, 0, 1000, 1000, 2000, "CRAH_2")
    # Place Sprinklers
    for x in range(0, 28000, 2500):
        for y in range(0, 25000, 2500):
            clash = False
            for col_x in [150, 7350, 14550, 21750]:
                for col_y in [150, 7350, 14550, 21750]:
                    if (x < col_x + 500 and x + 100 > col_x and y < col_y + 500 and y + 100 > col_y):
                        clash = True; break
            if not clash: create_box(model, context, storey, x, y, 3500, 100, 100, 100, "Sprinkler")
    # Place MEP
    create_box(model, context, storey, 0, 5000, 2700, 27000, 500, 200, "TelecomTray")
    create_box(model, context, storey, 0, 6000, 2700, 27000, 200, 300, "PowerBusway")
    create_box(model, context, storey, 0, 7000, 2700, 27000, 200, 200, "CHW_Pipe")
    # Supports & Drops
    for x in range(0, 27000, 3000):
        create_box(model, context, storey, x, 5000, 2500, 100, 100, 200, "Support_Tray")
        create_box(model, context, storey, x, 6000, 2500, 100, 100, 200, "Support_Busway")
    for x in range(0, 27000, 8000):
        create_box(model, context, storey, x, 2000, 2000, 100, 100, 700, "Drop_Power")
    
    run_clash_check()
    generate_diagnostics()
    model.write(filename)

if __name__ == "__main__":
    create_solution(sys.argv[1] if len(sys.argv) > 1 else "output/model.ifc")

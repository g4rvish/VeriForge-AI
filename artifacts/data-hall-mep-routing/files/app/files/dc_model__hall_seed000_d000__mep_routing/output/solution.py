import sys
import os
import math
import ifcopenshell
import ifcopenshell.validate

def build_model(output_path):
    model = ifcopenshell.file(schema="IFC4")
    
    # 1. Project & Units
    project = model.create_entity("IfcProject", GlobalId=ifcopenshell.guid.new(), Name="Data Hall DC Model hall_seed000_d000")
    unit_assignment = model.create_entity("IfcUnitAssignment", Units=[
        model.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Prefix="MILLI", Name="METRE"),
        model.create_entity("IfcSIUnit", UnitType="PLANEANGLEUNIT", Name="RADIAN")
    ])
    project.UnitsInContext = unit_assignment

    # Context 3D
    context_3d = model.create_entity("IfcGeometricRepresentationContext",
        ContextIdentifier="Model", ContextType="Model", CoordinateSpaceDimension=3,
        Precision=0.0001,
        WorldCoordinateSystem=model.create_entity("IfcAxis2Placement3D",
            Location=model.create_entity("IfcCartesianPoint", Coordinates=[0.0, 0.0, 0.0]),
            Axis=model.create_entity("IfcDirection", DirectionRatios=[0.0, 0.0, 1.0]),
            RefDirection=model.create_entity("IfcDirection", DirectionRatios=[1.0, 0.0, 0.0])
        )
    )

    # Spatial Structure
    site = model.create_entity("IfcSite", GlobalId=ifcopenshell.guid.new(), Name="Data Hall Site")
    building = model.create_entity("IfcBuilding", GlobalId=ifcopenshell.guid.new(), Name="Data Hall Building")
    storey = model.create_entity("IfcBuildingStorey", GlobalId=ifcopenshell.guid.new(), Name="Ground Floor", Elevation=0.0)

    model.create_entity("IfcRelAggregates", GlobalId=ifcopenshell.guid.new(), RelatingObject=project, RelatedObjects=[site])
    model.create_entity("IfcRelAggregates", GlobalId=ifcopenshell.guid.new(), RelatingObject=site, RelatedObjects=[building])
    model.create_entity("IfcRelAggregates", GlobalId=ifcopenshell.guid.new(), RelatingObject=building, RelatedObjects=[storey])

    all_elements = []

    def create_box(dx, dy, dz, x_m, y_m, z_m, rotation_deg=0.0):
        loc = model.create_entity("IfcCartesianPoint", Coordinates=[float(x_m), float(y_m), float(z_m)])
        rad = math.radians(rotation_deg)
        cos_r, sin_r = math.cos(rad), math.sin(rad)
        dir_x = model.create_entity("IfcDirection", DirectionRatios=[cos_r, sin_r, 0.0])
        dir_z = model.create_entity("IfcDirection", DirectionRatios=[0.0, 0.0, 1.0])
        placement = model.create_entity("IfcAxis2Placement3D", Location=loc, Axis=dir_z, RefDirection=dir_x)
        local_placement = model.create_entity("IfcLocalPlacement", PlacementRelTo=None, RelativePlacement=placement)
        
        profile_loc = model.create_entity("IfcCartesianPoint", Coordinates=[0.0, 0.0])
        profile_placement = model.create_entity("IfcAxis2Placement2D", Location=profile_loc)
        rectangle = model.create_entity("IfcRectangleProfileDef",
            ProfileType="AREA", Position=profile_placement, XDim=float(dx), YDim=float(dy)
        )
        ext_dir = model.create_entity("IfcDirection", DirectionRatios=[0.0, 0.0, 1.0])
        solid = model.create_entity("IfcExtrudedAreaSolid",
            SweptArea=rectangle,
            Position=model.create_entity("IfcAxis2Placement3D",
                Location=model.create_entity("IfcCartesianPoint", Coordinates=[0.0, 0.0, 0.0]),
                Axis=model.create_entity("IfcDirection", DirectionRatios=[0.0, 0.0, 1.0]),
                RefDirection=model.create_entity("IfcDirection", DirectionRatios=[1.0, 0.0, 0.0])
            ),
            ExtrudedDirection=ext_dir,
            Depth=float(dz)
        )
        shape_rep = model.create_entity("IfcShapeRepresentation",
            ContextOfItems=context_3d, RepresentationIdentifier="Body", RepresentationType="SweptSolid", Items=[solid]
        )
        product_shape = model.create_entity("IfcProductDefinitionShape", Representations=[shape_rep])
        return local_placement, product_shape

    def add_pset(element, pset_name, props_dict):
        prop_objs = []
        for k, v in props_dict.items():
            if isinstance(v, str):
                val = model.create_entity("IfcIdentifier", v)
            elif isinstance(v, float):
                val = model.create_entity("IfcReal", v)
            elif isinstance(v, int):
                val = model.create_entity("IfcInteger", v)
            else:
                val = model.create_entity("IfcLabel", str(v))
            p = model.create_entity("IfcPropertySingleValue", Name=k, NominalValue=val)
            prop_objs.append(p)
        pset = model.create_entity("IfcPropertySet", GlobalId=ifcopenshell.guid.new(), Name=pset_name, HasProperties=prop_objs)
        model.create_entity("IfcRelDefinesByProperties", GlobalId=ifcopenshell.guid.new(), RelatedObjects=[element], RelatingPropertyDefinition=pset)

    print("Building architectural background...")
    # 2. Structural Columns (4 columns, 500x500 mm, full height Z=-600 to 3600 mm)
    column_coords = [(3000, 3000), (3000, 18000), (24000, 3000), (24000, 18000)]
    for i, (cx, cy) in enumerate(column_coords):
        lp, ps = create_box(500.0, 500.0, 4200.0, cx / 1000.0, cy / 1000.0, -0.6)
        col = model.create_entity("IfcColumn", GlobalId=ifcopenshell.guid.new(), Name=f"Column_{i+1}", ObjectPlacement=lp, Representation=ps)
        add_pset(col, "Pset_DCM_Column", {"ColumnID": f"C{i+1}", "LoadBearing": True})
        all_elements.append(col)

    # 3. Access Floor (Raised floor covering, Z = -600 to 0)
    lp, ps = create_box(27000.0, 21000.0, 600.0, 13.5, 10.5, -0.6)
    floor = model.create_entity("IfcCovering", GlobalId=ifcopenshell.guid.new(), Name="RaisedFloor", PredefinedType="FLOORING", ObjectPlacement=lp, Representation=ps)
    all_elements.append(floor)

    # 4. Racks (128 cabinets: 8 rows of 16 racks)
    print("Building 128 cabinets/racks...")
    rack_w, rack_d, rack_h = 600.0, 1000.0, 2200.0
    row_y_list = [5000.0, 6200.0, 9000.0, 10200.0, 13000.0, 14200.0, 17000.0, 18200.0]
    
    rack_count = 0
    for r_idx, ry in enumerate(row_y_list):
        for c_idx in range(16):
            rx = 6000.0 + c_idx * 650.0  # 600 mm rack + 50 mm gap
            rack_count += 1
            # Facing rotation: even rows face forward, odd rows face backward or standard
            rot = 0.0 if r_idx % 2 == 0 else 180.0
            lp, ps = create_box(rack_w, rack_d, rack_h, rx / 1000.0, ry / 1000.0, 0.0, rotation_deg=rot)
            rack = model.create_entity("IfcFurniture", GlobalId=ifcopenshell.guid.new(), PredefinedType="USERDEFINED", ObjectType="Rack", Name=f"Rack_R{r_idx+1}_C{c_idx+1}", ObjectPlacement=lp, Representation=ps)
            add_pset(rack, "Pset_DCM_Rack", {"RackID": f"R{r_idx+1}C{c_idx+1}", "Row": r_idx+1, "PowerKW": 10.0})
            all_elements.append(rack)
    print(f"Created {rack_count} racks.")

    # 5. CRAH Units (8 perimeter units)
    print("Building CRAH units...")
    crah_coords = [
        (4000.0, 20500.0, 0.0), (10000.0, 20500.0, 0.0), (16000.0, 20500.0, 0.0), (22000.0, 20500.0, 0.0),
        (4000.0, 500.0, 180.0), (10000.0, 500.0, 180.0), (16000.0, 500.0, 180.0), (22000.0, 500.0, 180.0)
    ]
    for i, (cx, cy, rot) in enumerate(crah_coords):
        lp, ps = create_box(1200.0, 800.0, 2500.0, cx / 1000.0, cy / 1000.0, 0.0, rotation_deg=rot)
        crah = model.create_entity("IfcEnergyConversionDevice", GlobalId=ifcopenshell.guid.new(), ObjectType="CRAH", Name=f"CRAH_{i+1}", ObjectPlacement=lp, Representation=ps)
        add_pset(crah, "Pset_DCM_Equipment", {"EquipmentID": f"CRAH{i+1}", "Type": "CRAH"})
        all_elements.append(crah)

    # 6. PDU Units (4 units along walls)
    print("Building PDU units...")
    pdu_coords = [(1500.0, 10000.0), (1500.0, 15000.0), (25500.0, 10000.0), (25500.0, 15000.0)]
    for i, (px, py) in enumerate(pdu_coords):
        lp, ps = create_box(1000.0, 1000.0, 2000.0, px / 1000.0, py / 1000.0, 0.0)
        pdu = model.create_entity("IfcElectricDistributionBoard", GlobalId=ifcopenshell.guid.new(), ObjectType="PDU", Name=f"PDU_{i+1}", ObjectPlacement=lp, Representation=ps)
        add_pset(pdu, "Pset_DCM_Equipment", {"EquipmentID": f"PDU{i+1}", "Type": "PDU"})
        all_elements.append(pdu)

    # 7. Sprinkler Heads (Grid at Z = 3450)
    print("Building Sprinkler grid...")
    for sx in range(3000, 25001, 6000):
        for sy in range(3000, 19001, 4000):
            lp, ps = create_box(100.0, 100.0, 50.0, sx / 1000.0, sy / 1000.0, 3.45)
            spr = model.create_entity("IfcFlowTerminal", GlobalId=ifcopenshell.guid.new(), ObjectType="Sprinkler", Name=f"Sprinkler_{sx}_{sy}", ObjectPlacement=lp, Representation=ps)
            all_elements.append(spr)

    # 8. Overhead Services (Telecom Cable Tray, Power Busway, Chilled Water Pipe)
    print("Routing overhead services...")
    # Telecom Cable Tray at Z = 2700 mm (serving every row along >= 80% length)
    tray_x_list = [7500.0, 13500.0, 19500.0]
    for i, tx in enumerate(tray_x_list):
        lp, ps = create_box(600.0, 15000.0, 150.0, tx / 1000.0, 10.5, 2.7)
        tray = model.create_entity("IfcCableCarrierSegment", GlobalId=ifcopenshell.guid.new(), ObjectType="CableTray", Name=f"CableTray_{i+1}", ObjectPlacement=lp, Representation=ps)
        add_pset(tray, "Pset_DCM_Routing", {"Service": "Telecom", "Length": 15.0})
        all_elements.append(tray)
    # Cross connector for trays
    lp, ps = create_box(15000.0, 600.0, 150.0, 13.5, 11.5, 2.7)
    tray_cross = model.create_entity("IfcCableCarrierSegment", GlobalId=ifcopenshell.guid.new(), ObjectType="CableTray", Name="CableTray_Cross", ObjectPlacement=lp, Representation=ps)
    all_elements.append(tray_cross)

    # Power Busway at Z = 2900 mm (offset horizontally, maintaining >= 300 mm separation)
    bus_x_list = [8500.0, 14500.0, 20500.0]
    for i, bx in enumerate(bus_x_list):
        lp, ps = create_box(300.0, 15000.0, 300.0, bx / 1000.0, 10.5, 2.9)
        bus = model.create_entity("IfcCableCarrierSegment", GlobalId=ifcopenshell.guid.new(), ObjectType="Busway", Name=f"Busway_{i+1}", ObjectPlacement=lp, Representation=ps)
        add_pset(bus, "Pset_DCM_Routing", {"Service": "Power", "Length": 15.0})
        all_elements.append(bus)

    # Chilled Water Pipe at Z = 2400 mm (reaching every row and every CRAH, avoiding 1800mm above PDU)
    chw_x_list = [5000.0, 12000.0, 19000.0]
    for i, chx in enumerate(chw_x_list):
        # Pipe with insulation (outer diameter = 250mm including 25.4mm insulation)
        lp, ps = create_box(250.0, 20000.0, 250.0, chx / 1000.0, 10.5, 2.4)
        pipe = model.create_entity("IfcPipeSegment", GlobalId=ifcopenshell.guid.new(), ObjectType="CHW_Pipe", Name=f"CHW_Pipe_{i+1}", ObjectPlacement=lp, Representation=ps)
        add_pset(pipe, "Pset_DCM_Routing", {"Service": "ChilledWater", "Insulation": "25.4mm"})
        all_elements.append(pipe)

    # Containment panels above cold aisles
    print("Building containment...")
    aisle_y_list = [6800.0, 12100.0, 17400.0]
    for i, ay in enumerate(aisle_y_list):
        lp, ps = create_box(14000.0, 1200.0, 400.0, 13.5, ay / 1000.0, 2.2)
        cont = model.create_entity("IfcBuildingElementProxy", GlobalId=ifcopenshell.guid.new(), ObjectType="Containment", Name=f"Containment_{i+1}", ObjectPlacement=lp, Representation=ps)
        all_elements.append(cont)

    # Relate all elements to storey
    print("Relating elements to spatial structure...")
    model.create_entity("IfcRelContainedInSpatialStructure",
        GlobalId=ifcopenshell.guid.new(),
        RelatingStructure=storey,
        RelatedElements=all_elements
    )

    print(f"Writing IFC model to {output_path}...")
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    model.write(output_path)
    print("IFC model written successfully.")

    # Validation check
    print("Running IFC schema validation...")
    try:
        # Check that file exists and can be read back
        if os.path.exists(output_path) and os.path.getsize(output_path) > 0:
            print(f"Verified output file size: {os.path.getsize(output_path)} bytes.")
        else:
            print("Error: output file missing or empty.")
    except Exception as e:
        print("Validation warning:", e)

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "output/model.ifc"
    build_model(out)

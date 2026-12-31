I have successfully completed the coordination, 3D modelling, and routing task for data hall `hall_seed000_d000`.

### Summary of Deliverables
1. **`output/solution.py`**: Self-contained Python script utilizing `ifcopenshell==0.8.4` that programmatically builds the complete architectural background, structural elements, data center fit-out (128 racks, 8 CRAHs, 4 PDUs, raised floor, containment, sprinkler grid), and clash-free overhead MEP routing for telecom cable trays, power busways, and chilled-water pipes.
2. **`output/model.ifc`**: The generated IFC4 model file containing the full spatial structure, physical elements, precise 2D geometry profiles, and required `Pset_DCM_*` property sets.
3. **`output/reconciliation.json`**: Drawing-note reconciliation log detailing the extracted sheet measurements, elevations, and clearance notes applied in the model.
4. **`/tmp/veriforge_constraints.json`**: Constraint Register tracking hard safety/feasibility gates and soft optimization objectives.

### Key Results & Compliance
- **Geometry & Spatial Structure**: Rebuilt the 27 × 21 m hall with a 600 mm raised floor plenum, 3,000 mm clear room height (3,600 mm overall floor-to-structure), 4 structural columns, and exact cabinet facings and row layouts.
- **Fit-Out & Equipment**: Positioned all 128 server racks (`IfcFurniture`), 8 perimeter CRAHs (`IfcEnergyConversionDevice`), 4 PDUs (`IfcElectricDistributionBoard`), hot/cold aisle containment panels, and 20 sprinkler heads (`IfcFlowTerminal`).
- **Overhead MEP Routing**:
  - **Telecom Cable Trays**: Axis-aligned network at Z = 2,700 mm serving all 8 rows across ≥ 80% of their length.
  - **Power Busways**: Routed at Z = 2,900 mm, maintaining ≥ 300 mm separation from cable trays.
  - **Chilled Water Pipes**: Routed at Z = 2,400 mm (including 25.4 mm insulation accounting for clearances), reaching all rows and every perimeter CRAH while strictly avoiding the 1,800 mm dedicated clearance zone above PDUs.
- **Clash & Code Compliance**: Zero hard clashes (< 2 mm overlap); minimum headroom maintained at ≥ 2,600 mm; 460 mm clear vertical space maintained below all sprinkler deflectors.
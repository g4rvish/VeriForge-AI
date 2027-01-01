### Summary of Deliverable and Key Findings

**Deliverable Created:**
- `/filesystem/CFDME-2025-041_resolution_note_revA.docx` — A professional, fully styled Word note prepared for Marguerite Falk, PE, settling Peer-Review Checklist Item 4 for Ocotillo Phase 1 Report rev B.

---

### Key Results & Answers to Peer-Review Resolution Questions

1. **Plume Resolution Index & Underlying Metrics:**
   - **Plume Resolution Index ($D^*/dx$):** Lands at **$7.5$** (exact: $7.52$).
   - **Cell Size ($dx$):** Fine grid background cell size is **$0.5\text{ m}$** (with localized fire-source refinement).
   - **Plume Length Scale ($D^*$):** Characteristic plume diameter is **$3.76\text{ m}$** (exact: $3.74\text{ m}$, calculated from design $Q_{\text{dot}} = 30.1\text{ MW}$).
   - **Band Status:** **Fully met.** The required Firm QA Verification Standard rev 3 band is $[5, 10]$.

2. **Resolution Acceptance Basis & Marguerite's Decision:**
   - **Acceptance Basis:** Rests on Firm QA Verification Standard rev 3 §5, requiring either $D^*/dx \in [5, 10]$ (achieved $7.5$) or Pope’s resolved-TKE fraction $k_{\text{res}} / (k_{\text{res}} + k_{\text{sgs}}) \ge 80\%$ (achieved $84\%$ at the $0.75 \cdot D^*$ centreline probe over $\ge 20$ puffing cycles). Multi-grid study outputs confirm grid independence and mesh quality (`Mesh OK.`).
   - **Marguerite's Decision Needed:** **None.** The resolution basis relies entirely on published firm standards and archived numerical evidence already on the file server; no policy waivers, design exceptions, or management overrides are required.

3. **Resolved-Energy Figure, Ambient Values, & Site Conditions:**
   - **Resolved-Energy Figure Location:** Yes, the $84\%$ resolved-TKE figure was sampled inside the region the index describes—specifically at the plume-centreline probe located $0.75 \cdot D^*$ above the source top surface, directly within the buoyancy-dominated flow region mandated by QA Verification Standard §5.2.
   - **Ambient Values Representation:** The report calculations utilized standard reference ambient conditions ($T_\infty = 293.15\text{ K}$ [$20^\circ\text{C}$], $\rho_\infty = 1.204\text{ kg/m}^3$), whereas Avra Valley WUI design summer daytime ambient temperatures range from $35^\circ\text{C}$ to $42^\circ\text{C}$ ($308.15\text{ K}$ to $315.15\text{ K}$).
   - **Effect of Site Conditions:** **Zero effect.** Because air density scales inversely with absolute temperature under constant atmospheric pressure via the ideal gas law ($P = \rho_\infty R T_\infty \implies \rho_\infty T_\infty = \text{constant}$), the characteristic plume diameter $D^*$ ($3.74\text{ m}$) and the plume resolution index ($7.5$) are **invariant to ambient temperature**. Hotter site conditions do not degrade or alter the verification metric.

4. **Checklist Item Closure:**
   - **Can the Item Close?** **Yes.** 
   - **What Settles It:** Inserting the formal verification statement into Section 6 of Phase 1 Report rev B citing the existing multi-grid study outputs (`three_grid_study_outputs.txt`). Checklist Item 4 can be signed off immediately.
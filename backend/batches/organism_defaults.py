"""Typical (textbook order-of-magnitude) organism presets seeded by migration. NOT fitted to any strain: edit them in the admin.

T_min/T_opt/T_max: Rosso cardinal growth temperatures (deg C). pH_min..pH_max: acceptable control range used for alerts.
Kinetic defaults: mu_max (1/h), Ks (g/L), Yxs (g/g), Ypx (g/g), kd (1/h), m (g/g/h), a (g/g), b (g/g/h), lambda (h).
theoretical_yps (g/g): ethanol 0.511 (Gay-Lussac), citric acid 1.067 (anhydrous, from glucose), lactic acid 1.0 (homolactic);
None where there is no simple stoichiometric maximum (protein, enzyme, penicillin).
"""

ORGANISM_DEFAULTS = [
    dict(name="Saccharomyces cerevisiae", type="yeast", oxygen_requirement="facultative", t_min=5.0, t_opt=30.0, t_max=42.0,
         ph_min=4.5, ph_opt=5.0, ph_max=5.5, do_min=0.0, do_alerts=False, mu_max=0.40, ks=1.0, yxs=0.10, ypx=4.2, kd=0.005, m=0.02,
         a=4.2, b=0.03, lag_lambda=1.5, product_name="ethanol", theoretical_yps=0.511, gdcw_per_od=0.4),
    dict(name="Escherichia coli", type="bacterium", oxygen_requirement="aerobic", t_min=8.0, t_opt=37.0, t_max=48.0,
         ph_min=6.8, ph_opt=7.0, ph_max=7.2, do_min=30.0, do_alerts=True, mu_max=0.65, ks=0.05, yxs=0.45, ypx=0.06, kd=0.005, m=0.04,
         a=0.06, b=0.002, lag_lambda=0.5, product_name="recombinant protein", theoretical_yps=None, gdcw_per_od=0.4),
    dict(name="Bacillus subtilis", type="bacterium", oxygen_requirement="aerobic", t_min=10.0, t_opt=37.0, t_max=50.0,
         ph_min=6.8, ph_opt=7.0, ph_max=7.2, do_min=30.0, do_alerts=True, mu_max=0.60, ks=0.10, yxs=0.45, ypx=0.10, kd=0.005, m=0.03,
         a=0.10, b=0.003, lag_lambda=1.0, product_name="enzyme", theoretical_yps=None, gdcw_per_od=0.4),
    dict(name="Penicillium chrysogenum", type="filamentous fungus", oxygen_requirement="aerobic", t_min=10.0, t_opt=25.0, t_max=37.0,
         ph_min=6.4, ph_opt=6.6, ph_max=6.8, do_min=30.0, do_alerts=True, mu_max=0.16, ks=0.30, yxs=0.50, ypx=0.0, kd=0.003, m=0.02,
         a=0.0, b=0.006, lag_lambda=6.0, product_name="penicillin (secondary metabolite)", theoretical_yps=None, gdcw_per_od=0.4),
    dict(name="Aspergillus niger", type="filamentous fungus", oxygen_requirement="aerobic", t_min=10.0, t_opt=30.0, t_max=42.0,
         ph_min=1.5, ph_opt=2.5, ph_max=3.0, do_min=30.0, do_alerts=True, mu_max=0.20, ks=0.50, yxs=0.40, ypx=0.5, kd=0.005, m=0.02,
         a=0.5, b=0.02, lag_lambda=4.0, product_name="citric acid", theoretical_yps=1.067, gdcw_per_od=0.4),
    dict(name="Lactobacillus", type="bacterium", oxygen_requirement="microaerophilic", t_min=15.0, t_opt=37.0, t_max=45.0,
         ph_min=5.5, ph_opt=6.0, ph_max=6.5, do_min=0.0, do_alerts=False, mu_max=0.50, ks=0.50, yxs=0.15, ypx=6.0, kd=0.01, m=0.03,
         a=6.0, b=0.2, lag_lambda=1.0, product_name="lactic acid", theoretical_yps=1.0, gdcw_per_od=0.4),
]

# free-text organism name (lower case) contains keyword -> preset name
# NOTE order matters: "lactobacillus" contains "bacillus", so it must be tested first.
KEYWORDS = (
    ("lactobacillus", "Lactobacillus"), ("cerevisiae", "Saccharomyces cerevisiae"), ("e. coli", "Escherichia coli"),
    ("escherichia", "Escherichia coli"), ("bacillus", "Bacillus subtilis"), ("penicillium", "Penicillium chrysogenum"),
    ("aspergillus", "Aspergillus niger"),
)

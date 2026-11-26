# Chiffre d'affaires total par région (unités × prix_unitaire)
# Les données fournies ne contiennent que les unités vendues (colonne 'ventes').
# Sans prix unitaire, le chiffre d'affaires ne peut être calculé.
# Les totaux d'unités par région sont indiqués ci-dessous.

ca_total_par_region = {
    'Nord': 2550,  # 1200 + 1350 [base · document #1/1]
    'Sud': 2090,   # 980 + 1110 [base · document #1/1]
    'Est': 2370,   # 1500 + 870 [base · document #1/1]
    'Ouest': 1360, # 640 + 720 [base · document #1/1]
    'region_plus_forte': 'Nord'  # région avec le plus grand total d'unités [base · document #1/1]
}

# Si le prix unitaire était connu, le chiffre d'affaires total serait:
# ca_total_par_region['ca'] = ca_total_par_region['Nord'] * prix_unitaire_nord + ...

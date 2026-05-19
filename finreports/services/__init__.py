"""
Sage Pro service layer — extracted from the legacy views.py.

Each submodule has a single concern:
    db      - thin wrapper around raw SQL with ocean_stream search_path
    fx      - currency conversion helpers
    ifrs    - IFRS statement builders (BS / PL / CF / TB / Notes)
    esg     - structured ESG framework: GRI + IFRS S1/S2 disclosures
    ai      - Anthropic Claude assistant for finance workflows
"""

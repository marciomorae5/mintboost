"""Estilos CSS nativos inspirados no Linux Mint (suporta tema claro e escuro)."""

CSS = b"""
.mintboost-sidebar {
    background-color: alpha(@theme_fg_color, 0.035);
    border-right: 1px solid alpha(@theme_fg_color, 0.10);
    padding: 16px 10px;
}

.mintboost-brand-title {
    font-size: 16px;
    font-weight: 800;
    letter-spacing: -0.3px;
}

.mintboost-brand-sub {
    font-size: 11px;
    opacity: 0.65;
}

.mintboost-nav-row {
    border-radius: 9px;
    padding: 9px 12px;
    margin: 2px 0;
    font-weight: 600;
    font-size: 13px;
    background: transparent;
    border: none;
    box-shadow: none;
}

.mintboost-nav-row:hover {
    background-color: alpha(@theme_fg_color, 0.07);
}

.mintboost-nav-active,
.mintboost-nav-active:hover {
    background-color: rgba(47, 158, 102, 0.16);
    color: #2f9e66;
}

.mintboost-card {
    background-color: @theme_base_color;
    border: 1px solid alpha(@theme_fg_color, 0.10);
    border-radius: 12px;
    padding: 16px;
}

.mintboost-hero-card {
    background-color: @theme_base_color;
    border: 1px solid rgba(47, 158, 102, 0.30);
    border-radius: 14px;
    padding: 20px;
}

.mintboost-page-title {
    font-size: 22px;
    font-weight: 800;
    letter-spacing: -0.4px;
}

.mintboost-page-subtitle {
    font-size: 13px;
    opacity: 0.72;
}

.mintboost-section-title {
    font-size: 14px;
    font-weight: 700;
}

.mintboost-muted {
    font-size: 12px;
    opacity: 0.68;
}

.mintboost-badge {
    border-radius: 999px;
    padding: 2px 9px;
    font-size: 11px;
    font-weight: 700;
    background-color: alpha(@theme_fg_color, 0.09);
}

.mintboost-badge-mint {
    background-color: rgba(47, 158, 102, 0.16);
    color: #2f9e66;
}

.mintboost-badge-amber {
    background-color: rgba(230, 154, 30, 0.18);
    color: #c97f10;
}

.mintboost-badge-red {
    background-color: rgba(220, 76, 65, 0.16);
    color: #c73c32;
}

.mintboost-btn-primary {
    background-image: none;
    background-color: #2f9e66;
    color: #ffffff;
    font-weight: 700;
    border-radius: 9px;
    border: none;
    padding: 9px 18px;
    box-shadow: none;
}

.mintboost-btn-primary:hover {
    background-color: #278857;
}

.mintboost-btn-primary:disabled {
    background-color: alpha(#2f9e66, 0.45);
    color: alpha(#ffffff, 0.8);
}

.mintboost-btn-secondary {
    background-image: none;
    background-color: alpha(@theme_fg_color, 0.07);
    border: 1px solid alpha(@theme_fg_color, 0.12);
    border-radius: 9px;
    padding: 8px 14px;
    font-weight: 600;
    box-shadow: none;
}

.mintboost-btn-secondary:hover {
    background-color: alpha(@theme_fg_color, 0.12);
}

.mintboost-btn-danger {
    background-image: none;
    background-color: rgba(220, 76, 65, 0.12);
    color: #c73c32;
    border: 1px solid rgba(220, 76, 65, 0.28);
    border-radius: 9px;
    padding: 7px 14px;
    font-weight: 600;
    box-shadow: none;
}

.mintboost-log-view {
    font-family: monospace;
    font-size: 11.5px;
    padding: 10px;
    background-color: #151a18;
    color: #d7e5de;
}

.mintboost-log-frame {
    border-radius: 10px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
}

.mintboost-item-row {
    border-radius: 10px;
    padding: 10px 12px;
    background-color: alpha(@theme_fg_color, 0.025);
    border: 1px solid alpha(@theme_fg_color, 0.07);
}

.mintboost-item-row:hover {
    background-color: alpha(@theme_fg_color, 0.05);
}

.mintboost-stat-value {
    font-size: 20px;
    font-weight: 800;
}

.mintboost-health-score {
    font-size: 26px;
    font-weight: 800;
}

.mintboost-tip-row {
    padding: 4px 0;
    font-size: 12.5px;
}

progressbar.mintboost-progress trough {
    min-height: 8px;
    border-radius: 999px;
    background-color: alpha(@theme_fg_color, 0.10);
}

progressbar.mintboost-progress progress {
    min-height: 8px;
    border-radius: 999px;
    background-color: #2f9e66;
}
"""

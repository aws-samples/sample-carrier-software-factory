import { jsx as e, jsxs as t, Fragment as C } from "react/jsx-runtime";
import { useAppApi as We } from "@kirocrew/app-sdk";
import { PageHeader as Je } from "@kirocrew/app-sdk/ui";
import { createContext as Xe, useState as $, useRef as ke, useMemo as He, useCallback as Qe, useEffect as de, Fragment as ea, useContext as qe, useLayoutEffect as aa } from "react";
const ta = '.fc{--fc-bg: var(--bg, #F2F4F7);--fc-surface: var(--card, #FFFFFF);--fc-surface-2: var(--bg-elevated, #E9EDF2);--fc-fg: var(--text-strong, #232F3E);--fc-fg-2: var(--text, #3A4656);--fc-muted: var(--muted, #5F6B7A);--fc-border: var(--border, #D5DCE4);--fc-border-soft: var(--border, #E9EDF2);--fc-action: var(--accent, #ED7100);--fc-action-on: var(--accent-fg, #1B2532);--fc-action-subtle: var(--accent-subtle, #FEF4EB);--fc-ring: var(--ring, #ED7100);--fc-radius-sm: var(--radius-sm, 6px);--fc-radius-md: var(--radius-md, 8px);--fc-radius-lg: var(--radius-lg, 12px);--fc-mono: var(--mono, "JetBrains Mono", ui-monospace, Menlo, monospace);--fc-shadow: var(--shadow-sm, 0 1px 2px rgba(35, 47, 62, .06));--fc-accent: #ED7100;--fc-accent-text: #9A4A00;--fc-success: #00777A;--fc-warn: #8A5A00;--fc-danger: #B42318;--fc-tint-hot: #FEF4EB;--fc-tint-ok: #E6F2F2;--fc-tint-dim: color-mix(in srgb, var(--fc-muted) 12%, var(--fc-surface));--fc-tint-warn: #FDF3DC;--fc-tint-danger: #FDECEA;--fc-chart-1: #008F96;--fc-chart-2: #ED7100;--fc-chart-3: #5A62C8;--fc-chart-4: #8C8C00;--fc-chart-5: #C24F8A;--fc-chart-6: #7A5FD0;--fc-chart-other: #9AA7B4;--fc-grid: color-mix(in srgb, var(--fc-fg) 9%, var(--fc-surface));color:var(--fc-fg-2);font-size:14px;line-height:1.5}.fc[data-fc-theme=factory][data-fc-mode=dark]{--fc-accent: #F08A24;--fc-accent-text: #FFB46B;--fc-success: #3CC4C7;--fc-warn: #E5B455;--fc-danger: #F2837A;--fc-tint-hot: rgba(240, 138, 36, .16);--fc-tint-ok: rgba(60, 196, 199, .14);--fc-tint-warn: rgba(229, 180, 85, .16);--fc-tint-danger: rgba(242, 131, 122, .16);--fc-chart-1: #109499;--fc-chart-2: #DB6A10;--fc-chart-3: #6E74DC;--fc-chart-4: #8E8E12;--fc-chart-5: #C95A94;--fc-chart-6: #8A72E0;--fc-chart-other: #5F6B7A}.fc *,.fc *:before,.fc *:after{box-sizing:border-box}.fc-page{display:flex;flex-direction:column;gap:16px;padding:0 24px 32px;overflow-y:auto;flex:1;min-height:0}.fc-page[data-loading]>:not(.fc-toolbar):not([role=alert]){opacity:.45;transition:opacity .15s;pointer-events:none}.fc-num{font-variant-numeric:tabular-nums}.fc-sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}.fc-toolbar{display:flex;flex-wrap:wrap;align-items:center;gap:8px}.fc-seg{display:inline-flex;padding:2px;gap:2px;border:1px solid var(--fc-border);border-radius:var(--fc-radius-md);background:var(--fc-surface)}.fc-seg button{min-height:28px;padding:0 10px;border:0;border-radius:var(--fc-radius-sm);background:transparent;color:var(--fc-muted);font:inherit;font-size:13px;cursor:pointer;transition:background-color .12s,color .12s}.fc-seg button:hover{color:var(--fc-fg)}.fc-seg button[aria-pressed=true]{background:var(--fc-action-subtle);color:var(--fc-fg);font-weight:600}.fc-btn{display:inline-flex;align-items:center;gap:6px;min-height:32px;padding:0 12px;border:1px solid var(--fc-border);border-radius:var(--fc-radius-md);background:var(--fc-surface);color:var(--fc-fg-2);font:inherit;font-size:13px;cursor:pointer;transition:border-color .12s,background-color .12s}.fc-btn:hover{border-color:var(--fc-muted)}.fc-btn-primary{background:var(--fc-action);border-color:var(--fc-action);color:var(--fc-action-on);font-weight:600}.fc-btn-primary:hover{filter:brightness(1.05)}.fc-btn:disabled{opacity:.45;cursor:not-allowed}.fc-toolbar-field{display:inline-flex;align-items:center;gap:6px}.fc-toolbar select{min-height:32px;padding:0 8px;border:1px solid var(--fc-border);border-radius:var(--fc-radius-md);background:var(--fc-surface);color:var(--fc-fg);font:inherit;font-size:13px;cursor:pointer;transition:border-color .12s}.fc-toolbar select:hover{border-color:var(--fc-muted)}.fc button:focus-visible,.fc a:focus-visible,.fc input:focus-visible,.fc th[aria-sort] button:focus-visible{outline:2px solid var(--fc-ring);outline-offset:2px}.fc-link{color:var(--fc-fg);text-decoration:none}.fc-link:hover{text-decoration:underline;text-underline-offset:2px}.fc-link-btn{all:unset;cursor:pointer;color:var(--fc-fg);text-decoration:underline;text-underline-offset:2px}.fc-link-btn:focus-visible{outline:2px solid var(--fc-ring);outline-offset:2px;border-radius:2px}.fc-warn-text{color:var(--fc-warn)}.fc-reviews{white-space:nowrap}.fc-chip{display:inline-flex;align-items:center;gap:6px;padding:2px 8px;border-radius:9999px;background:var(--fc-tint-dim);color:var(--fc-muted);font-size:12px;font-weight:600;white-space:nowrap}.fc-chip:before{content:"";width:6px;height:6px;border-radius:9999px;background:currentColor}.fc-chip[data-tone=ok]{background:var(--fc-tint-ok);color:var(--fc-success)}.fc-chip[data-tone=hot]{background:var(--fc-tint-hot);color:var(--fc-accent-text)}.fc-chip[data-tone=warn]{background:var(--fc-tint-warn);color:var(--fc-warn)}.fc-chip[data-tone=danger]{background:var(--fc-tint-danger);color:var(--fc-danger)}.fc-chip-plain:before{display:none}.fc-tier{display:inline-block;min-width:28px;padding:1px 6px;border:1px solid var(--fc-border);border-radius:var(--fc-radius-sm);color:var(--fc-fg);font:600 12px/1.4 var(--fc-mono);text-align:center}.fc-panel{background:var(--fc-surface);border:1px solid var(--fc-border);border-radius:var(--fc-radius-lg);box-shadow:var(--fc-shadow);padding:16px 20px;min-width:0}.fc-panel-head{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:12px;flex-wrap:wrap}.fc-panel-title{margin:0;font-size:14px;font-weight:600;color:var(--fc-fg)}.fc-panel-note{color:var(--fc-muted);font-size:12px}.fc-grid-2{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(420px,1fr))}.fc-hero{display:grid;gap:16px;grid-template-columns:minmax(300px,380px) minmax(0,1fr)}@media(max-width:960px){.fc-hero,.fc-grid-2{grid-template-columns:1fr}}.fc-kpis{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(170px,1fr))}.fc-tile{background:var(--fc-surface);border:1px solid var(--fc-border);border-radius:var(--fc-radius-md);padding:12px 16px;min-width:0}.fc-tile-label{color:var(--fc-muted);font-size:12px;font-weight:600;letter-spacing:.04em;text-transform:uppercase}.fc-tile-value{margin-top:4px;color:var(--fc-fg);font-size:22px;font-weight:700;line-height:1.15;letter-spacing:-.01em;font-variant-numeric:tabular-nums}.fc-tile-sub{margin-top:2px;color:var(--fc-muted);font-size:12px;font-variant-numeric:tabular-nums}.fc-burn{position:relative;overflow:hidden}.fc-burn:before{content:"";position:absolute;inset:0 auto 0 0;width:4px;background:var(--fc-accent)}.fc-burn-value{margin:4px 0 0;color:var(--fc-fg);font-size:40px;font-weight:700;line-height:1.1;letter-spacing:-.02em;font-variant-numeric:tabular-nums}.fc-burn-sub{color:var(--fc-muted);font-size:13px;font-variant-numeric:tabular-nums}.fc-meter{height:8px;margin:14px 0 6px;border-radius:9999px;background:var(--fc-grid);overflow:hidden}.fc-meter>span{display:block;height:100%;border-radius:9999px;background:var(--fc-accent)}.fc-meter[data-tone=danger]>span{background:var(--fc-danger)}.fc-meter-legend{display:flex;justify-content:space-between;gap:8px;color:var(--fc-muted);font-size:12px;font-variant-numeric:tabular-nums}.fc-facts{display:grid;grid-template-columns:auto 1fr;gap:4px 12px;margin:14px 0 0;font-size:13px}.fc-facts dt{color:var(--fc-muted)}.fc-facts dd{margin:0;color:var(--fc-fg);text-align:right;font-variant-numeric:tabular-nums}.fc-chart{position:relative;width:100%}.fc-chart svg{display:block;overflow:visible}.fc-chart text{fill:var(--fc-muted);font-size:12px;font-family:inherit;font-variant-numeric:tabular-nums}.fc-tooltip{position:absolute;pointer-events:none;transform:translate(-50%,calc(-100% - 10px));padding:6px 8px;border:1px solid var(--fc-border);border-radius:var(--fc-radius-sm);background:var(--fc-surface);color:var(--fc-fg);box-shadow:0 4px 12px #0000001f;font-size:12px;white-space:nowrap;font-variant-numeric:tabular-nums}.fc-legend{display:flex;flex-wrap:wrap;gap:4px 14px;color:var(--fc-muted);font-size:12px}.fc-legend i{display:inline-block;width:14px;height:0;margin-right:6px;vertical-align:middle;border-top:2px solid var(--fc-accent)}.fc-legend i[data-kind=budget]{border-top:2px dashed var(--fc-muted)}.fc-legend i[data-kind=pace]{border-top:2px dotted var(--fc-accent)}.fc-legend i[data-kind=over]{border-top:2px solid var(--fc-danger)}.fc-chart .fc-budget-label{fill:var(--fc-danger)}.fc-chart .fc-tick-on{fill:var(--fc-fg);font-weight:600}.fc-tooltip .fc-tip-row{display:flex;justify-content:space-between;gap:16px;color:var(--fc-fg-2)}.fc-tooltip .fc-tip-hint{margin-top:4px;color:var(--fc-muted)}.fc-chip-btn{border:1px solid transparent;font-family:inherit;cursor:pointer}.fc-chip-btn:hover,.fc-chip-btn[aria-pressed=true]{border-color:currentColor}.fc-daychip{display:inline-flex;align-items:center;gap:4px;padding:2px 4px 2px 10px;border:1px solid var(--fc-accent);border-radius:9999px;background:var(--fc-tint-hot);color:var(--fc-accent-text);font-size:12px;font-weight:600}.fc-daychip button{border:0;background:transparent;color:inherit;font:inherit;font-size:15px;line-height:1;padding:0 4px;cursor:pointer}.fc-bars{display:grid;gap:6px;margin:0;padding:0;list-style:none}.fc-bar{display:grid;grid-template-columns:minmax(110px,34%) 1fr 72px;align-items:center;gap:10px;font-size:13px}.fc-bar-label{overflow:hidden;color:var(--fc-fg-2);text-overflow:ellipsis;white-space:nowrap}.fc-bar-track{height:14px;border-radius:0 4px 4px 0;background:var(--fc-grid)}.fc-bar-fill{height:100%;min-width:2px;border-radius:0 4px 4px 0;background:var(--fc-chart-1)}.fc-bar-fill[data-other=true]{background:var(--fc-chart-other)}.fc-bar-value{color:var(--fc-fg);text-align:right;font-variant-numeric:tabular-nums}.fc-bar-meta{color:var(--fc-muted);font-size:12px}.fc-table-wrap{overflow-x:auto}.fc-table{width:100%;border-collapse:collapse;font-size:13px}.fc-table th{padding:6px 10px;border-bottom:1px solid var(--fc-border);background:var(--fc-surface-2);color:var(--fc-muted);font-size:12px;font-weight:600;letter-spacing:.04em;text-align:left;text-transform:uppercase;white-space:nowrap}.fc-table th:first-child{border-top-left-radius:var(--fc-radius-sm)}.fc-table th:last-child{border-top-right-radius:var(--fc-radius-sm)}.fc-table th button{padding:0;border:0;background:none;color:inherit;font:inherit;letter-spacing:inherit;text-transform:inherit;cursor:pointer}.fc-table td{padding:8px 10px;border-bottom:1px solid var(--fc-border-soft);color:var(--fc-fg-2);vertical-align:middle}.fc-table tr:last-child td{border-bottom:0}.fc-table .fc-r{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}.fc-table tr[data-tone=hot] td{background:var(--fc-tint-hot)}.fc-table tr[data-tone=dim] td{color:var(--fc-muted)}.fc-issue{white-space:nowrap}.fc-title{display:inline-block;max-width:min(420px,32vw);overflow:hidden;vertical-align:bottom;text-overflow:ellipsis;white-space:nowrap}.fc-dash{color:var(--fc-muted)}.fc-banner{display:flex;align-items:flex-start;gap:10px;padding:10px 14px;border:1px solid var(--fc-border);border-left:4px solid var(--fc-warn);border-radius:var(--fc-radius-md);background:var(--fc-tint-warn);color:var(--fc-fg);font-size:13px}.fc-banner[data-tone=danger]{border-left-color:var(--fc-danger);background:var(--fc-tint-danger)}.fc-banner[data-tone=info]{border-left-color:var(--fc-muted);background:var(--fc-tint-dim)}.fc-banner strong{color:var(--fc-fg)}.fc-empty{display:flex;flex-direction:column;align-items:center;gap:6px;padding:48px 16px;color:var(--fc-muted);text-align:center}.fc-empty-title{color:var(--fc-fg);font-size:15px;font-weight:600}.fc-skel{border-radius:var(--fc-radius-md);background:linear-gradient(90deg,var(--fc-grid) 0%,var(--fc-surface-2) 50%,var(--fc-grid) 100%);background-size:200% 100%;animation:fc-shimmer 1.4s linear infinite}@keyframes fc-shimmer{0%{background-position:200% 0}to{background-position:-200% 0}}@media(prefers-reduced-motion:reduce){.fc-skel{animation:none}.fc *{transition:none!important}}.fc-form{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(240px,1fr))}.fc-field{display:grid;gap:4px}.fc-field label,.fc-field-label{color:var(--fc-fg-2);font-size:12px;font-weight:600}.fc-field>.fc-seg{justify-self:start}.fc-field input,.fc-field select{min-height:34px;padding:0 10px;border:1px solid var(--fc-border);border-radius:var(--fc-radius-md);background:var(--fc-bg);color:var(--fc-fg);font:inherit;font-size:13px}.fc-field input[aria-invalid=true]{border-color:var(--fc-danger)}.fc-field small{color:var(--fc-muted);font-size:12px}.fc-coverage{display:flex;flex-wrap:wrap;gap:6px 16px;margin:0;padding:0;list-style:none;color:var(--fc-muted);font-size:12px}.fc[data-fc-theme=kiro]{--fc-bg: var(--bg, #ffffff);--fc-surface: var(--card, #ffffff);--fc-surface-2: var(--panel-strong, #f5f5f5);--fc-hover: var(--bg-hover, #f0f0f0);--fc-fg: var(--text-strong, #19161d);--fc-fg-2: var(--text, #4a464f);--fc-muted: var(--muted, #5e5966);--fc-border: var(--border, #e4e4e7);--fc-border-soft: var(--border, #e4e4e7);--fc-border-strong: var(--border-strong, #d4d4d8);--fc-action: var(--accent, #8e48ff);--fc-action-on: var(--accent-fg, #ffffff);--fc-action-hover: var(--accent-hover, #7a35e0);--fc-action-subtle: var(--accent-subtle, rgba(142, 72, 255, .12));--fc-glow: var(--accent-glow, rgba(142, 72, 255, .15));--fc-ring: var(--ring, #8e48ff);--fc-shadow: var(--shadow-sm, 0 1px 2px rgba(0, 0, 0, .06));--fc-accent: var(--accent, #8e48ff);--fc-accent-text: #8e48ff;--fc-aim: var(--aim, #8041e6);--fc-tint-aim: var(--aim-subtle, rgba(128, 65, 230, .12));--fc-success: #005028;--fc-warn: #524500;--fc-danger: #771425;--fc-tint-hot: var(--accent-subtle, rgba(142, 72, 255, .12));--fc-tint-ok: var(--ok-subtle, rgba(0, 133, 67, .12));--fc-tint-dim: var(--bg-hover, #f0f0f0);--fc-tint-warn: var(--warn-subtle, rgba(163, 138, 0, .1));--fc-tint-danger: var(--danger-subtle, rgba(217, 37, 68, .1));--fc-meter-bad: var(--danger, #d92544);--fc-chart-1: #8e48ff;--fc-chart-2: #008f7a;--fc-chart-3: #e25d22;--fc-chart-4: #2f7fd6;--fc-chart-5: #b08600;--fc-chart-6: #c4459a;--fc-chart-other: #a1a1aa;--fc-grid: var(--border, #e4e4e7);color:var(--fc-fg-2)}.fc[data-fc-theme=kiro][data-fc-mode=dark]{--fc-action-hover: color-mix(in srgb, var(--fc-action) 85%, #000);--fc-accent-text: #b07fff;--fc-aim: var(--aim, #c19aff);--fc-tint-aim: var(--aim-subtle, rgba(193, 154, 255, .15));--fc-success: #7ee787;--fc-warn: var(--warn, #e0b94d);--fc-danger: #ffa198;--fc-chart-1: #9f63ff;--fc-chart-2: #14a87c;--fc-chart-3: #d9682e;--fc-chart-4: #4a90e6;--fc-chart-5: #b08a10;--fc-chart-6: #d0569f;--fc-chart-other: #5e5966}.fc[data-fc-theme=kiro] .fc-seg{border-radius:var(--fc-radius-lg)}.fc[data-fc-theme=kiro] .fc-seg button{min-height:0;padding:6px 10px;border:1px solid transparent;border-radius:var(--fc-radius-md);font-size:12px;font-weight:500}.fc[data-fc-theme=kiro] .fc-seg button:hover{color:var(--fc-fg-2);background:var(--fc-hover)}.fc[data-fc-theme=kiro] .fc-seg button[aria-pressed=true]{border-color:var(--fc-border);background:var(--fc-surface);color:var(--fc-accent-text);font-weight:500;box-shadow:var(--fc-shadow)}.fc[data-fc-theme=kiro] .fc-btn{min-height:0;padding:4px 10px;background:transparent;transition:all .15s}.fc[data-fc-theme=kiro] .fc-btn:hover{border-color:var(--fc-border-strong);background:var(--fc-hover)}.fc[data-fc-theme=kiro] .fc-btn:active{transform:scale(.97)}.fc[data-fc-theme=kiro] .fc-btn-primary{background:var(--fc-action);border-color:var(--fc-action);color:var(--fc-action-on);font-weight:400}.fc[data-fc-theme=kiro] .fc-btn-primary:hover{filter:none;background:var(--fc-action-hover);border-color:var(--fc-action-hover);box-shadow:0 0 12px var(--fc-glow)}.fc[data-fc-theme=kiro] .fc-btn:disabled{opacity:.3}.fc[data-fc-theme=kiro] .fc-toolbar select{min-height:0;padding:4px 8px}.fc[data-fc-theme=kiro] .fc-toolbar select:hover{border-color:var(--fc-border-strong);background:var(--fc-hover)}.fc[data-fc-theme=kiro] .fc-chip{gap:4px;padding:2px 8px;font:500 12px/1.4 var(--fc-mono)}.fc[data-fc-theme=kiro] .fc-chip:before{display:none}.fc[data-fc-theme=kiro] .fc-tier{border:0;border-radius:9999px;background:var(--fc-tint-aim);color:var(--fc-aim);font-weight:500}.fc[data-fc-theme=kiro] .fc-chip[data-tone=hot]{background:var(--fc-tint-aim);color:var(--fc-aim)}.fc[data-fc-theme=kiro] .fc-panel{padding:20px}.fc[data-fc-theme=kiro] .fc-tile{padding:14px 16px;transition:border-color .15s,box-shadow .15s}.fc[data-fc-theme=kiro] .fc-tile:hover{border-color:var(--fc-border-strong)}.fc[data-fc-theme=kiro] .fc-tile-label{font-size:12px;font-weight:500}.fc[data-fc-theme=kiro] .fc-tile-value{font-size:24px;line-height:1;letter-spacing:-.025em;margin-top:6px}.fc[data-fc-theme=kiro] .fc-tile-sub{margin-top:6px}.fc[data-fc-theme=kiro] .fc-burn{border-color:var(--fc-accent);box-shadow:0 0 0 1px var(--fc-tint-hot),var(--fc-shadow)}.fc[data-fc-theme=kiro] .fc-burn:before{display:none}.fc[data-fc-theme=kiro] .fc-burn-value{letter-spacing:-.025em}.fc[data-fc-theme=kiro] .fc-meter{background:var(--fc-hover)}.fc[data-fc-theme=kiro] .fc-meter[data-tone=danger]>span{background:var(--fc-meter-bad)}.fc[data-fc-theme=kiro] .fc-bar-track{background:var(--fc-hover);border-radius:0 3px 3px 0}.fc[data-fc-theme=kiro] .fc-table{font-size:13px}.fc[data-fc-theme=kiro] .fc-table th{height:40px;padding:0 10px;background:transparent;color:var(--fc-fg);font-size:12px;font-weight:500;letter-spacing:0;text-transform:none}.fc[data-fc-theme=kiro] .fc-table td{border-bottom-color:var(--fc-border)}.fc[data-fc-theme=kiro] .fc-table tbody tr{transition:background-color .15s}.fc[data-fc-theme=kiro] .fc-table tbody tr:hover td{background:var(--fc-hover)}.fc[data-fc-theme=kiro] .fc-chart .fc-gridline{stroke-dasharray:4 6}.fc[data-fc-theme=kiro] .fc-tooltip{border-color:var(--fc-border-strong);border-radius:var(--fc-radius-lg);padding:6px 10px;font-size:11px;box-shadow:var(--shadow-lg, 0 12px 28px rgba(0, 0, 0, .12))}.fc[data-fc-theme=kiro] .fc-banner{border-left-width:1px;border-radius:var(--fc-radius-lg);border-color:color-mix(in srgb,var(--fc-warn) 30%,transparent)}.fc[data-fc-theme=kiro] .fc-banner[data-tone=danger]{border-color:color-mix(in srgb,var(--fc-danger) 40%,transparent);color:var(--fc-danger)}.fc[data-fc-theme=kiro] .fc-banner[data-tone=danger] strong{color:inherit}.fc[data-fc-theme=kiro] .fc-banner[data-tone=info]{border-color:var(--fc-border);background:var(--fc-surface)}.fc[data-fc-theme=kiro] .fc-field label,.fc[data-fc-theme=kiro] .fc-field-label{font-weight:500}.fc[data-fc-theme=kiro] .fc-field input,.fc[data-fc-theme=kiro] .fc-field select{padding:8px 12px;background:var(--fc-surface)}.fc[data-fc-theme=kiro] .fc-field input:hover{border-color:var(--fc-border-strong)}.fc[data-fc-theme=kiro] .fc-field input:focus-visible{outline:2px solid transparent;border-color:var(--fc-ring);box-shadow:0 0 0 1px var(--fc-fg),0 0 0 3px var(--fc-action-subtle)}.fc[data-fc-theme=kiro] .fc-skel{border-radius:6px;background:linear-gradient(90deg,var(--fc-surface-2) 0%,var(--fc-hover) 50%,var(--fc-surface-2) 100%);background-size:200% 100%;animation-duration:1.6s}.fc[data-fc-palette]{background:var(--bg);color:var(--fc-fg-2)}.fc[data-fc-palette] .fc-page{background:var(--bg)}.fc-themes{display:grid;gap:6px;grid-template-columns:repeat(auto-fill,minmax(min(100%,150px),1fr))}.fc-theme{display:flex;align-items:center;gap:8px;min-width:0;padding:6px 8px;border:1px solid var(--fc-border);border-radius:var(--fc-radius-md);background:var(--fc-surface);color:var(--fc-fg-2);font:inherit;font-size:12px;text-align:left;cursor:pointer;transition:border-color .15s,background-color .15s}.fc-theme:hover{border-color:var(--fc-muted)}.fc-theme[aria-checked=true]{border-color:var(--fc-action);box-shadow:0 0 0 1px var(--fc-action);color:var(--fc-fg);font-weight:600}.fc-theme:focus-visible{outline:2px solid var(--fc-ring);outline-offset:2px}.fc-theme-sw{position:relative;flex:none;width:28px;height:20px;overflow:hidden;border:1px solid var(--fc-border);border-radius:4px;background:var(--fc-surface-2)}.fc-theme-sw i{position:absolute;top:4px;right:10px;bottom:4px;left:4px;border-radius:2px;background:var(--fc-surface)}.fc-theme-sw b{position:absolute;top:4px;right:4px;bottom:4px;width:4px;border-radius:2px;background:var(--fc-action)}.fc-theme-label{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.fc .fc-row-btn{cursor:pointer}.fc .fc-row-btn:hover td,.fc .fc-row-btn:focus-visible td{background:var(--fc-row-hover, color-mix(in srgb, var(--fc-accent) 8%, transparent))}.fc .fc-row-btn:focus-visible{outline:2px solid var(--fc-accent);outline-offset:-2px}.fc .fc-stage-table td{vertical-align:middle}.fc .fc-stage-cell{display:grid;grid-template-columns:minmax(60px,1fr) auto;gap:8px;align-items:center}', ra = ".fc[data-fc-palette=emerald][data-fc-mode=light]{--bg:#fafafa;--bg-accent:#f5f5f5;--bg-elevated:#ffffff;--bg-hover:#f0f0f0;--card:#ffffff;--card-fg:#18181b;--card-hl:rgba(0,0,0,.03);--panel:#fafafa;--panel-strong:#f5f5f5;--chrome:rgba(250,250,250,.95);--text:#3f3f46;--text-strong:#18181b;--muted:#71717a;--muted-strong:#52525b;--muted-fg:#fff;--border:#e4e4e7;--border-strong:#d4d4d8;--border-hover:#a1a1aa;--accent:#047558;--accent-fg:#fff;--accent-hover:#059669;--accent-subtle:rgba(4,117,88,.12);--accent-glow:rgba(4,117,88,.18);--ring:#047558;--ok:#16a34a;--ok-fg:#000;--ok-subtle:rgba(22,163,74,.1);--warn:#a16207;--warn-fg:#fff;--warn-subtle:rgba(161,98,7,.1);--danger:#dc2626;--danger-fg:#fff;--danger-subtle:rgba(220,38,38,.1);--info:#0891b2;--info-fg:#000;--aim:#7c3aed;--aim-fg:#fff;--aim-subtle:rgba(124,58,237,.12);--clarify:#a16207;--clarify-subtle:rgba(161,98,7,.06);--json-key:#001080;--json-str:#A31515;--json-num:#098658;--json-bool:#0000FF;--diff-add:rgba(22,163,74,.12);--diff-add-text:#1a7f37;--diff-del:rgba(220,38,38,.12);--diff-del-text:#cf222e;--diff-hunk:rgba(4,117,88,.12);--diff-hunk-text:#065f46;--diff-meta-text:#1f2328;--shadow-sm:0 1px 2px rgba(0,0,0,.06);--shadow-md:0 4px 12px rgba(0,0,0,.08),0 0 0 1px rgba(0,0,0,.04);--shadow-lg:0 12px 28px rgba(0,0,0,.12);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#0d622c;--fc-warn:#503104;--fc-danger:#791515;--fc-info:#055467;--fc-aim:#7c3aed;--fc-accent-text:#047558;--fc-action-hover:#04875e;--fc-chart-1:#047558;--fc-chart-2:#8e48ff;--fc-chart-3:#e25d22;--fc-chart-4:#2f7fd6;--fc-chart-5:#b08600;--fc-chart-6:#c4459a}.fc[data-fc-palette=emerald][data-fc-mode=dark]{--bg:#12141a;--bg-accent:#14161d;--bg-elevated:#1a1d25;--bg-hover:#262a35;--card:#181b22;--card-fg:#f4f4f5;--card-hl:rgba(255,255,255,.05);--panel:#12141a;--panel-strong:#1a1d25;--chrome:rgba(18,20,26,.95);--text:#e4e4e7;--text-strong:#fafafa;--muted:#7f7f88;--muted-strong:#52525b;--muted-fg:#fff;--border:#27272a;--border-strong:#3f3f46;--border-hover:#52525b;--accent:#00d492;--accent-fg:#000;--accent-hover:#34d399;--accent-subtle:rgba(4,117,88,.2);--accent-glow:rgba(4,117,88,.35);--ring:#10b981;--ok:#22c55e;--ok-fg:#000;--ok-subtle:rgba(34,197,94,.12);--warn:#eab308;--warn-fg:#000;--warn-subtle:rgba(234,179,8,.12);--danger:#ef4444;--danger-fg:#000;--danger-subtle:rgba(239,68,68,.12);--info:#0891b2;--info-fg:#000;--aim:#a78bfa;--aim-fg:#000;--aim-subtle:rgba(167,139,250,.15);--clarify:#eab308;--clarify-subtle:rgba(234,179,8,.08);--json-key:#9CDCFE;--json-str:#CE9178;--json-num:#B5CEA8;--json-bool:#569CD6;--diff-add:rgba(46,160,67,.15);--diff-add-text:#7ee787;--diff-del:rgba(248,81,73,.15);--diff-del-text:#ffa198;--diff-hunk:rgba(4,117,88,.2);--diff-hunk-text:#6ee7b7;--diff-meta-text:#e6edf3;--shadow-sm:0 1px 2px rgba(0,0,0,.2);--shadow-md:0 4px 12px rgba(0,0,0,.25),0 0 0 1px rgba(255,255,255,.03);--shadow-lg:0 12px 28px rgba(0,0,0,.35);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#22c55e;--fc-warn:#eab308;--fc-danger:#f15757;--fc-info:#0891b2;--fc-aim:#a78bfa;--fc-accent-text:#00d492;--fc-action-hover:#34d399;--fc-chart-1:#00aa75;--fc-chart-2:#9f63ff;--fc-chart-3:#d9682e;--fc-chart-4:#4a90e6;--fc-chart-5:#b08a10;--fc-chart-6:#d0569f}.fc[data-fc-palette=monokai][data-fc-mode=light]{--bg:#fafaf5;--bg-accent:#f0f0e8;--bg-elevated:#ffffff;--bg-hover:#e8e8e0;--card:#ffffff;--card-fg:#272822;--card-hl:rgba(0,0,0,.03);--panel:#fafaf5;--panel-strong:#f0f0e8;--chrome:rgba(250,250,245,.95);--text:#49483e;--text-strong:#272822;--muted:#75715e;--muted-strong:#6a6a5b;--muted-fg:#fff;--border:#d8d8d0;--border-strong:#c8c8c0;--border-hover:#a0a090;--accent:#467c00;--accent-fg:#fff;--accent-hover:#7da022;--accent-subtle:rgba(106,139,30,.12);--accent-glow:rgba(106,139,30,.15);--ring:#6a8b1e;--ok:#6a8b1e;--ok-fg:#000;--ok-subtle:rgba(106,139,30,.1);--warn:#9a8b20;--warn-fg:#000;--warn-subtle:rgba(154,139,32,.1);--danger:#c4175a;--danger-fg:#fff;--danger-subtle:rgba(196,23,90,.1);--info:#2a8a9e;--info-fg:#000;--aim:#7c3aed;--aim-fg:#fff;--aim-subtle:rgba(124,58,237,.12);--clarify:#9a8b20;--clarify-subtle:rgba(154,139,32,.06);--json-key:#2a8a9e;--json-str:#9a8b20;--json-num:#7c3aed;--json-bool:#c4175a;--diff-add:rgba(106,139,30,.12);--diff-add-text:#4a6b10;--diff-del:rgba(196,23,90,.12);--diff-del-text:#c4175a;--diff-hunk:rgba(42,138,158,.12);--diff-hunk-text:#1a6a7e;--diff-meta-text:#272822;--shadow-sm:0 1px 2px rgba(0,0,0,.06);--shadow-md:0 4px 12px rgba(0,0,0,.08),0 0 0 1px rgba(0,0,0,.04);--shadow-lg:0 12px 28px rgba(0,0,0,.12);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#405312;--fc-warn:#4d4610;--fc-danger:#6c0d32;--fc-info:#18505c;--fc-aim:#7c3aed;--fc-accent-text:#467c00;--fc-action-hover:#64801b;--fc-chart-1:#467c00;--fc-chart-2:#8e48ff;--fc-chart-3:#008f7a;--fc-chart-4:#e25d22;--fc-chart-5:#2f7fd6;--fc-chart-6:#c4459a}.fc[data-fc-palette=monokai][data-fc-mode=dark]{--bg:#272822;--bg-accent:#2d2e27;--bg-elevated:#3e3d32;--bg-hover:#49483e;--card:#2d2e27;--card-fg:#f8f8f2;--card-hl:rgba(255,255,255,.05);--panel:#272822;--panel-strong:#3e3d32;--chrome:rgba(39,40,34,.95);--text:#f8f8f2;--text-strong:#ffffff;--muted:#94907a;--muted-strong:#6a6a5b;--muted-fg:#fff;--border:#49483e;--border-strong:#5c5b50;--border-hover:#75715e;--accent:#a6e22e;--accent-fg:#000;--accent-hover:#b6f23e;--accent-subtle:rgba(166,226,46,.15);--accent-glow:rgba(166,226,46,.25);--ring:#a6e22e;--ok:#a6e22e;--ok-fg:#000;--ok-subtle:rgba(166,226,46,.12);--warn:#e6db74;--warn-fg:#000;--warn-subtle:rgba(230,219,116,.12);--danger:#f92672;--danger-fg:#000;--danger-subtle:rgba(249,38,114,.12);--info:#66d9ef;--info-fg:#000;--aim:#ae81ff;--aim-fg:#000;--aim-subtle:rgba(174,129,255,.15);--clarify:#e6db74;--clarify-subtle:rgba(230,219,116,.08);--json-key:#66d9ef;--json-str:#e6db74;--json-num:#ae81ff;--json-bool:#f92672;--diff-add:rgba(166,226,46,.15);--diff-add-text:#a6e22e;--diff-del:rgba(249,38,114,.15);--diff-del-text:#f92672;--diff-hunk:rgba(102,217,239,.15);--diff-hunk-text:#66d9ef;--diff-meta-text:#f8f8f2;--shadow-sm:0 1px 2px rgba(0,0,0,.3);--shadow-md:0 4px 12px rgba(0,0,0,.35),0 0 0 1px rgba(255,255,255,.03);--shadow-lg:0 12px 28px rgba(0,0,0,.45);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#a6e22e;--fc-warn:#e6db74;--fc-danger:#fb699e;--fc-info:#66d9ef;--fc-aim:#ba94ff;--fc-accent-text:#a6e22e;--fc-action-hover:#b6f23e;--fc-chart-1:#749e20;--fc-chart-2:#9f63ff;--fc-chart-3:#14a87c;--fc-chart-4:#d9682e;--fc-chart-5:#4a90e6;--fc-chart-6:#d0569f}.fc[data-fc-palette=solarized][data-fc-mode=light]{--bg:#fdf6e3;--bg-accent:#eee8d5;--bg-elevated:#ffffff;--bg-hover:#e6dfcc;--card:#ffffff;--card-fg:#073642;--card-hl:rgba(0,0,0,.03);--panel:#fdf6e3;--panel-strong:#eee8d5;--chrome:rgba(253,246,227,.95);--text:#586e75;--text-strong:#073642;--muted:#657272;--muted-strong:#839496;--muted-fg:#000;--border:#d6cdb5;--border-strong:#c6bda5;--border-hover:#a09880;--accent:#007b72;--accent-fg:#fff;--accent-hover:#35bdb3;--accent-subtle:rgba(42,161,152,.12);--accent-glow:rgba(42,161,152,.15);--ring:#2aa198;--ok:#859900;--ok-fg:#000;--ok-subtle:rgba(133,153,0,.1);--warn:#b58900;--warn-fg:#000;--warn-subtle:rgba(181,137,0,.1);--danger:#dc322f;--danger-fg:#fff;--danger-subtle:rgba(220,50,47,.1);--info:#268bd2;--info-fg:#000;--aim:#6c71c4;--aim-fg:#000;--aim-subtle:rgba(108,113,196,.12);--clarify:#b58900;--clarify-subtle:rgba(181,137,0,.06);--json-key:#268bd2;--json-str:#2aa198;--json-num:#d33682;--json-bool:#859900;--diff-add:rgba(133,153,0,.12);--diff-add-text:#586e00;--diff-del:rgba(220,50,47,.12);--diff-del-text:#dc322f;--diff-hunk:rgba(38,139,210,.12);--diff-hunk-text:#1a6ba2;--diff-meta-text:#073642;--shadow-sm:0 1px 2px rgba(0,0,0,.06);--shadow-md:0 4px 12px rgba(0,0,0,.08),0 0 0 1px rgba(0,0,0,.04);--shadow-lg:0 12px 28px rgba(0,0,0,.12);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#505c00;--fc-warn:#5a4400;--fc-danger:#791c1a;--fc-info:#16517a;--fc-aim:#6166b0;--fc-accent-text:#007b72;--fc-action-hover:#25827c;--fc-chart-1:#059b90;--fc-chart-2:#8e48ff;--fc-chart-3:#e25d22;--fc-chart-4:#2f7fd6;--fc-chart-5:#b08600;--fc-chart-6:#c4459a}.fc[data-fc-palette=solarized][data-fc-mode=dark]{--bg:#002b36;--bg-accent:#073642;--bg-elevated:#0a3f4c;--bg-hover:#134956;--card:#073642;--card-fg:#eee8d5;--card-hl:rgba(255,255,255,.04);--panel:#002b36;--panel-strong:#073642;--chrome:rgba(0,43,54,.95);--text:#93a1a1;--text-strong:#eee8d5;--muted:#879da5;--muted-strong:#586e75;--muted-fg:#000;--border:#1a4f5c;--border-strong:#2a6070;--border-hover:#3a7080;--accent:#7ad8cd;--accent-fg:#000;--accent-hover:#35bdb3;--accent-subtle:rgba(42,161,152,.15);--accent-glow:rgba(42,161,152,.25);--ring:#2aa198;--ok:#859900;--ok-fg:#000;--ok-subtle:rgba(133,153,0,.12);--warn:#b58900;--warn-fg:#000;--warn-subtle:rgba(181,137,0,.12);--danger:#dc322f;--danger-fg:#fff;--danger-subtle:rgba(220,50,47,.12);--info:#268bd2;--info-fg:#000;--aim:#6c71c4;--aim-fg:#000;--aim-subtle:rgba(108,113,196,.15);--clarify:#b58900;--clarify-subtle:rgba(181,137,0,.08);--json-key:#268bd2;--json-str:#2aa198;--json-num:#d33682;--json-bool:#859900;--diff-add:rgba(133,153,0,.15);--diff-add-text:#859900;--diff-del:rgba(220,50,47,.15);--diff-del-text:#dc322f;--diff-hunk:rgba(38,139,210,.15);--diff-hunk-text:#268bd2;--diff-meta-text:#eee8d5;--shadow-sm:0 1px 2px rgba(0,0,0,.3);--shadow-md:0 4px 12px rgba(0,0,0,.35),0 0 0 1px rgba(255,255,255,.02);--shadow-lg:0 12px 28px rgba(0,0,0,.45);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#9dad33;--fc-warn:#c39f30;--fc-danger:#e87a78;--fc-info:#4da0da;--fc-aim:#9ea1d8;--fc-accent-text:#7ad8cd;--fc-action-hover:#35bdb3;--fc-chart-1:#139489;--fc-chart-2:#9f63ff;--fc-chart-3:#d9682e;--fc-chart-4:#4a90e6;--fc-chart-5:#b08a10;--fc-chart-6:#d0569f}.fc[data-fc-palette=amber][data-fc-mode=light]{--bg:#fafafa;--bg-accent:#f5f5f5;--bg-elevated:#ffffff;--bg-hover:#f0f0f0;--card:#ffffff;--card-fg:#18181b;--card-hl:rgba(0,0,0,.03);--panel:#fafafa;--panel-strong:#f5f5f5;--chrome:rgba(250,250,250,.95);--text:#3f3f46;--text-strong:#18181b;--muted:#71717a;--muted-strong:#52525b;--muted-fg:#fff;--border:#e4e4e7;--border-strong:#d4d4d8;--border-hover:#a1a1aa;--accent:#bb4d00;--accent-fg:#fff;--accent-hover:#f59e0b;--accent-subtle:rgba(217,119,6,.12);--accent-glow:rgba(217,119,6,.15);--ring:#d97706;--ok:#16a34a;--ok-fg:#000;--ok-subtle:rgba(22,163,74,.1);--warn:#a16207;--warn-fg:#fff;--warn-subtle:rgba(161,98,7,.1);--danger:#dc2626;--danger-fg:#fff;--danger-subtle:rgba(220,38,38,.1);--info:#2563eb;--info-fg:#fff;--aim:#7c3aed;--aim-fg:#fff;--aim-subtle:rgba(124,58,237,.12);--clarify:#a16207;--clarify-subtle:rgba(161,98,7,.06);--json-key:#2563eb;--json-str:#16a34a;--json-num:#7c3aed;--json-bool:#dc2626;--diff-add:rgba(22,163,74,.12);--diff-add-text:#1a7f37;--diff-del:rgba(220,38,38,.12);--diff-del-text:#cf222e;--diff-hunk:rgba(37,99,235,.12);--diff-hunk-text:#0550ae;--diff-meta-text:#1f2328;--shadow-sm:0 1px 2px rgba(0,0,0,.06);--shadow-md:0 4px 12px rgba(0,0,0,.08),0 0 0 1px rgba(0,0,0,.04);--shadow-lg:0 12px 28px rgba(0,0,0,.12);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#0d622c;--fc-warn:#503104;--fc-danger:#791515;--fc-info:#153988;--fc-aim:#7c3aed;--fc-accent-text:#bb4d00;--fc-action-hover:#a46a07;--fc-chart-1:#bb4d00;--fc-chart-2:#8e48ff;--fc-chart-3:#008f7a;--fc-chart-4:#2f7fd6;--fc-chart-5:#b08600;--fc-chart-6:#c4459a}.fc[data-fc-palette=amber][data-fc-mode=dark]{--bg:#12141a;--bg-accent:#14161d;--bg-elevated:#1a1d25;--bg-hover:#262a35;--card:#181b22;--card-fg:#f4f4f5;--card-hl:rgba(255,255,255,.05);--panel:#12141a;--panel-strong:#1a1d25;--chrome:rgba(18,20,26,.95);--text:#e4e4e7;--text-strong:#fafafa;--muted:#7f7f88;--muted-strong:#52525b;--muted-fg:#fff;--border:#27272a;--border-strong:#3f3f46;--border-hover:#52525b;--accent:#ffd230;--accent-fg:#000;--accent-hover:#fbb860;--accent-subtle:rgba(245,158,50,.15);--accent-glow:rgba(245,158,50,.25);--ring:#f59e32;--ok:#22c55e;--ok-fg:#000;--ok-subtle:rgba(34,197,94,.12);--warn:#eab308;--warn-fg:#000;--warn-subtle:rgba(234,179,8,.12);--danger:#ef4444;--danger-fg:#000;--danger-subtle:rgba(239,68,68,.12);--info:#0891b2;--info-fg:#000;--aim:#a78bfa;--aim-fg:#000;--aim-subtle:rgba(167,139,250,.15);--clarify:#eab308;--clarify-subtle:rgba(234,179,8,.08);--json-key:#3b82f6;--json-str:#22c55e;--json-num:#a78bfa;--json-bool:#ef4444;--diff-add:rgba(46,160,67,.15);--diff-add-text:#7ee787;--diff-del:rgba(248,81,73,.15);--diff-del-text:#ffa198;--diff-hunk:rgba(56,139,253,.15);--diff-hunk-text:#79c0ff;--diff-meta-text:#e6edf3;--shadow-sm:0 1px 2px rgba(0,0,0,.2);--shadow-md:0 4px 12px rgba(0,0,0,.25),0 0 0 1px rgba(255,255,255,.03);--shadow-lg:0 12px 28px rgba(0,0,0,.35);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#22c55e;--fc-warn:#eab308;--fc-danger:#f15757;--fc-info:#0891b2;--fc-aim:#a78bfa;--fc-accent-text:#ffd230;--fc-action-hover:#fbb860;--fc-chart-1:#a6881f;--fc-chart-2:#9f63ff;--fc-chart-3:#14a87c;--fc-chart-4:#d9682e;--fc-chart-5:#4a90e6;--fc-chart-6:#d0569f}.fc[data-fc-palette=dracula][data-fc-mode=light]{--bg:#f8f8f2;--bg-accent:#f0f0e8;--bg-elevated:#ffffff;--bg-hover:#e8e8e0;--card:#ffffff;--card-fg:#282a36;--card-hl:rgba(0,0,0,.03);--panel:#f8f8f2;--panel-strong:#f0f0e8;--chrome:rgba(248,248,242,.95);--text:#44475a;--text-strong:#282a36;--muted:#5f6fa2;--muted-strong:#7283b5;--muted-fg:#fff;--border:#d8d8d0;--border-strong:#c8c8c0;--border-hover:#a0a098;--accent:#7c3aed;--accent-fg:#fff;--accent-hover:#9055ff;--accent-subtle:rgba(124,58,237,.12);--accent-glow:rgba(124,58,237,.15);--ring:#7c3aed;--ok:#16a34a;--ok-fg:#000;--ok-subtle:rgba(22,163,74,.1);--warn:#a16207;--warn-fg:#fff;--warn-subtle:rgba(161,98,7,.1);--danger:#dc2626;--danger-fg:#fff;--danger-subtle:rgba(220,38,38,.1);--info:#0891b2;--info-fg:#000;--aim:#c026d3;--aim-fg:#fff;--aim-subtle:rgba(192,38,211,.12);--clarify:#a16207;--clarify-subtle:rgba(161,98,7,.06);--json-key:#0e7490;--json-str:#16a34a;--json-num:#7c3aed;--json-bool:#c026d3;--diff-add:rgba(22,163,74,.12);--diff-add-text:#1a7f37;--diff-del:rgba(220,38,38,.12);--diff-del-text:#cf222e;--diff-hunk:rgba(8,145,178,.12);--diff-hunk-text:#0e7490;--diff-meta-text:#282a36;--shadow-sm:0 1px 2px rgba(0,0,0,.06);--shadow-md:0 4px 12px rgba(0,0,0,.08),0 0 0 1px rgba(0,0,0,.04);--shadow-lg:0 12px 28px rgba(0,0,0,.12);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#0d622c;--fc-warn:#503104;--fc-danger:#791515;--fc-info:#055467;--fc-aim:#b123c2;--fc-accent-text:#7c3aed;--fc-action-hover:#8a52f5;--fc-chart-1:#7c3aed;--fc-chart-2:#008f7a;--fc-chart-3:#e25d22;--fc-chart-4:#2f7fd6;--fc-chart-5:#b08600;--fc-chart-6:#c4459a}.fc[data-fc-palette=dracula][data-fc-mode=dark]{--bg:#282a36;--bg-accent:#2d2f3d;--bg-elevated:#383a4a;--bg-hover:#44475a;--card:#2d2f3d;--card-fg:#f8f8f2;--card-hl:rgba(255,255,255,.05);--panel:#282a36;--panel-strong:#383a4a;--chrome:rgba(40,42,54,.95);--text:#f8f8f2;--text-strong:#ffffff;--muted:#8692b9;--muted-strong:#7283b5;--muted-fg:#fff;--border:#44475a;--border-strong:#565970;--border-hover:#6272a4;--accent:#d5acff;--accent-fg:#000;--accent-hover:#d4b0ff;--accent-subtle:rgba(189,147,249,.15);--accent-glow:rgba(189,147,249,.25);--ring:#bd93f9;--ok:#50fa7b;--ok-fg:#000;--ok-subtle:rgba(80,250,123,.12);--warn:#f1fa8c;--warn-fg:#000;--warn-subtle:rgba(241,250,140,.12);--danger:#ff5555;--danger-fg:#000;--danger-subtle:rgba(255,85,85,.12);--info:#8be9fd;--info-fg:#000;--aim:#ff79c6;--aim-fg:#000;--aim-subtle:rgba(255,121,198,.15);--clarify:#f1fa8c;--clarify-subtle:rgba(241,250,140,.08);--json-key:#8be9fd;--json-str:#f1fa8c;--json-num:#bd93f9;--json-bool:#ff79c6;--diff-add:rgba(80,250,123,.15);--diff-add-text:#50fa7b;--diff-del:rgba(255,85,85,.15);--diff-del-text:#ff5555;--diff-hunk:rgba(139,233,253,.15);--diff-hunk-text:#8be9fd;--diff-meta-text:#f8f8f2;--shadow-sm:0 1px 2px rgba(0,0,0,.3);--shadow-md:0 4px 12px rgba(0,0,0,.35),0 0 0 1px rgba(255,255,255,.03);--shadow-lg:0 12px 28px rgba(0,0,0,.45);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#50fa7b;--fc-warn:#f1fa8c;--fc-danger:#ff7979;--fc-info:#8be9fd;--fc-aim:#ff81c9;--fc-accent-text:#d5acff;--fc-action-hover:#d4b0ff;--fc-chart-1:#936bb9;--fc-chart-2:#14a87c;--fc-chart-3:#d9682e;--fc-chart-4:#4a90e6;--fc-chart-5:#b08a10;--fc-chart-6:#d0569f}.fc[data-fc-palette=nord][data-fc-mode=light]{--bg:#eceff4;--bg-accent:#e5e9f0;--bg-elevated:#ffffff;--bg-hover:#d8dee9;--card:#ffffff;--card-fg:#2e3440;--card-hl:rgba(0,0,0,.03);--panel:#eceff4;--panel-strong:#e5e9f0;--chrome:rgba(236,239,244,.95);--text:#4c566a;--text-strong:#2e3440;--muted:#5d6982;--muted-strong:#6b7893;--muted-fg:#000;--border:#d8dee9;--border-strong:#c8ced9;--border-hover:#a0a8b8;--accent:#4a6a98;--accent-fg:#fff;--accent-hover:#6d91bc;--accent-subtle:rgba(94,129,172,.12);--accent-glow:rgba(94,129,172,.15);--ring:#5e81ac;--ok:#689d6a;--ok-fg:#000;--ok-subtle:rgba(104,157,106,.1);--warn:#d08770;--warn-fg:#000;--warn-subtle:rgba(208,135,112,.1);--danger:#bf616a;--danger-fg:#000;--danger-subtle:rgba(191,97,106,.1);--info:#5e81ac;--info-fg:#000;--aim:#b48ead;--aim-fg:#000;--aim-subtle:rgba(180,142,173,.12);--clarify:#d08770;--clarify-subtle:rgba(208,135,112,.06);--json-key:#4a6a98;--json-str:#689d6a;--json-num:#b48ead;--json-bool:#5e81ac;--diff-add:rgba(104,157,106,.12);--diff-add-text:#4a7a4c;--diff-del:rgba(191,97,106,.12);--diff-del-text:#a5444d;--diff-hunk:rgba(94,129,172,.12);--diff-hunk-text:#4a6d96;--diff-meta-text:#2e3440;--shadow-sm:0 1px 2px rgba(0,0,0,.06);--shadow-md:0 4px 12px rgba(0,0,0,.08),0 0 0 1px rgba(0,0,0,.04);--shadow-lg:0 12px 28px rgba(0,0,0,.12);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#3e5e40;--fc-warn:#684438;--fc-danger:#69353a;--fc-info:#374b64;--fc-aim:#82667d;--fc-accent-text:#4a6a98;--fc-action-hover:#5a789c;--fc-chart-1:#5687cd;--fc-chart-2:#b08600;--fc-chart-3:#c4459a;--fc-chart-4:#8e48ff;--fc-chart-5:#008f7a;--fc-chart-6:#e25d22}.fc[data-fc-palette=nord][data-fc-mode=dark]{--bg:#2e3440;--bg-accent:#333a47;--bg-elevated:#3b4252;--bg-hover:#434c5e;--card:#333a47;--card-fg:#eceff4;--card-hl:rgba(255,255,255,.04);--panel:#2e3440;--panel-strong:#3b4252;--chrome:rgba(46,52,64,.95);--text:#d8dee9;--text-strong:#eceff4;--muted:#949eb3;--muted-strong:#6b7893;--muted-fg:#000;--border:#434c5e;--border-strong:#4c566a;--border-hover:#5e6a82;--accent:#88c0d0;--accent-fg:#000;--accent-hover:#9dd0de;--accent-subtle:rgba(136,192,208,.15);--accent-glow:rgba(136,192,208,.25);--ring:#88c0d0;--ok:#a3be8c;--ok-fg:#000;--ok-subtle:rgba(163,190,140,.12);--warn:#ebcb8b;--warn-fg:#000;--warn-subtle:rgba(235,203,139,.12);--danger:#bf616a;--danger-fg:#000;--danger-subtle:rgba(191,97,106,.12);--info:#81a1c1;--info-fg:#000;--aim:#b48ead;--aim-fg:#000;--aim-subtle:rgba(180,142,173,.15);--clarify:#ebcb8b;--clarify-subtle:rgba(235,203,139,.08);--json-key:#88c0d0;--json-str:#a3be8c;--json-num:#b48ead;--json-bool:#81a1c1;--diff-add:rgba(163,190,140,.15);--diff-add-text:#a3be8c;--diff-del:rgba(191,97,106,.15);--diff-del-text:#bf616a;--diff-hunk:rgba(129,161,193,.15);--diff-hunk-text:#81a1c1;--diff-meta-text:#eceff4;--shadow-sm:0 1px 2px rgba(0,0,0,.3);--shadow-md:0 4px 12px rgba(0,0,0,.35),0 0 0 1px rgba(255,255,255,.02);--shadow-lg:0 12px 28px rgba(0,0,0,.45);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#a5bf8e;--fc-warn:#ebcb8b;--fc-danger:#d79da3;--fc-info:#89a7c5;--fc-aim:#c9aec4;--fc-accent-text:#88c0d0;--fc-action-hover:#9dd0de;--fc-chart-1:#0e8fa9;--fc-chart-2:#b08a10;--fc-chart-3:#d0569f;--fc-chart-4:#9f63ff;--fc-chart-5:#14a87c;--fc-chart-6:#d9682e}.fc[data-fc-palette=rosepine][data-fc-mode=light]{--bg:#faf4ed;--bg-accent:#f2e9e1;--bg-elevated:#ffffff;--bg-hover:#ebe5dd;--card:#ffffff;--card-fg:#575279;--card-hl:rgba(0,0,0,.03);--panel:#faf4ed;--panel-strong:#f2e9e1;--chrome:rgba(250,244,237,.95);--text:#575279;--text-strong:#26233a;--muted:#716c7f;--muted-strong:#797593;--muted-fg:#000;--border:#e0d8d0;--border-strong:#d0c8c0;--border-hover:#b0a8a0;--accent:#d7827e;--accent-fg:#000;--accent-hover:#e09490;--accent-subtle:rgba(215,130,126,.12);--accent-glow:rgba(215,130,126,.15);--ring:#d7827e;--ok:#56949f;--ok-fg:#000;--ok-subtle:rgba(86,148,159,.1);--warn:#ea9d34;--warn-fg:#000;--warn-subtle:rgba(234,157,52,.1);--danger:#b4637a;--danger-fg:#000;--danger-subtle:rgba(180,99,122,.1);--info:#907aa9;--info-fg:#000;--aim:#907aa9;--aim-fg:#000;--aim-subtle:rgba(144,122,169,.12);--clarify:#ea9d34;--clarify-subtle:rgba(234,157,52,.06);--json-key:#56949f;--json-str:#ea9d34;--json-num:#907aa9;--json-bool:#b4637a;--diff-add:rgba(86,148,159,.12);--diff-add-text:#3e7a84;--diff-del:rgba(180,99,122,.12);--diff-del-text:#9e4a64;--diff-hunk:rgba(144,122,169,.12);--diff-hunk-text:#705a8e;--diff-meta-text:#26233a;--shadow-sm:0 1px 2px rgba(0,0,0,.06);--shadow-md:0 4px 12px rgba(0,0,0,.08),0 0 0 1px rgba(0,0,0,.04);--shadow-lg:0 12px 28px rgba(0,0,0,.12);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#34595f;--fc-warn:#754e1a;--fc-danger:#633643;--fc-info:#544762;--fc-aim:#78658c;--fc-accent-text:#a66461;--fc-action-hover:#e09490;--fc-chart-1:#cc7c78;--fc-chart-2:#8e48ff;--fc-chart-3:#008f7a;--fc-chart-4:#2f7fd6;--fc-chart-5:#b08600;--fc-chart-6:#c4459a}.fc[data-fc-palette=rosepine][data-fc-mode=dark]{--bg:#191724;--bg-accent:#1f1d2e;--bg-elevated:#26233a;--bg-hover:#2a2740;--card:#1f1d2e;--card-fg:#e0def4;--card-hl:rgba(255,255,255,.04);--panel:#191724;--panel-strong:#26233a;--chrome:rgba(25,23,36,.95);--text:#e0def4;--text-strong:#ffffff;--muted:#84809a;--muted-strong:#908cad;--muted-fg:#fff;--border:#2a2740;--border-strong:#393552;--border-hover:#524f67;--accent:#ebbcba;--accent-fg:#000;--accent-hover:#f0d0ce;--accent-subtle:rgba(235,188,186,.15);--accent-glow:rgba(235,188,186,.25);--ring:#ebbcba;--ok:#9ccfd8;--ok-fg:#000;--ok-subtle:rgba(156,207,216,.12);--warn:#f6c177;--warn-fg:#000;--warn-subtle:rgba(246,193,119,.12);--danger:#eb6f92;--danger-fg:#000;--danger-subtle:rgba(235,111,146,.12);--info:#c4a7e7;--info-fg:#000;--aim:#c4a7e7;--aim-fg:#000;--aim-subtle:rgba(196,167,231,.15);--clarify:#f6c177;--clarify-subtle:rgba(246,193,119,.08);--json-key:#9ccfd8;--json-str:#f6c177;--json-num:#c4a7e7;--json-bool:#eb6f92;--diff-add:rgba(156,207,216,.15);--diff-add-text:#9ccfd8;--diff-del:rgba(235,111,146,.15);--diff-del-text:#eb6f92;--diff-hunk:rgba(196,167,231,.15);--diff-hunk-text:#c4a7e7;--diff-meta-text:#e0def4;--shadow-sm:0 1px 2px rgba(0,0,0,.3);--shadow-md:0 4px 12px rgba(0,0,0,.35),0 0 0 1px rgba(255,255,255,.02);--shadow-lg:0 12px 28px rgba(0,0,0,.45);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#9ccfd8;--fc-warn:#f6c177;--fc-danger:#eb6f92;--fc-info:#c4a7e7;--fc-aim:#c4a7e7;--fc-accent-text:#ebbcba;--fc-action-hover:#f0d0ce;--fc-chart-1:#bd6060;--fc-chart-2:#9f63ff;--fc-chart-3:#14a87c;--fc-chart-4:#4a90e6;--fc-chart-5:#b08a10;--fc-chart-6:#d0569f}.fc[data-fc-palette=catppuccin][data-fc-mode=light]{--bg:#eff1f5;--bg-accent:#e6e9ef;--bg-elevated:#ffffff;--bg-hover:#dce0e8;--card:#ffffff;--card-fg:#4c4f69;--card-hl:rgba(0,0,0,.03);--panel:#eff1f5;--panel-strong:#e6e9ef;--chrome:rgba(239,241,245,.95);--text:#4c4f69;--text-strong:#1e1e2e;--muted:#676a7d;--muted-strong:#7c7f93;--muted-fg:#000;--border:#dce0e8;--border-strong:#ccd0da;--border-hover:#acb0be;--accent:#8839ef;--accent-fg:#fff;--accent-hover:#9d50ff;--accent-subtle:rgba(136,57,239,.12);--accent-glow:rgba(136,57,239,.15);--ring:#8839ef;--ok:#40a02b;--ok-fg:#000;--ok-subtle:rgba(64,160,43,.1);--warn:#df8e1d;--warn-fg:#000;--warn-subtle:rgba(223,142,29,.1);--danger:#d20f39;--danger-fg:#fff;--danger-subtle:rgba(210,15,57,.1);--info:#1e66f5;--info-fg:#fff;--aim:#ea76cb;--aim-fg:#000;--aim-subtle:rgba(234,118,203,.12);--clarify:#df8e1d;--clarify-subtle:rgba(223,142,29,.06);--json-key:#1e66f5;--json-str:#40a02b;--json-num:#8839ef;--json-bool:#d20f39;--diff-add:rgba(64,160,43,.12);--diff-add-text:#2a8a1a;--diff-del:rgba(210,15,57,.12);--diff-del-text:#b80d30;--diff-hunk:rgba(30,102,245,.12);--diff-hunk-text:#1654cc;--diff-meta-text:#1e1e2e;--shadow-sm:0 1px 2px rgba(0,0,0,.06);--shadow-md:0 4px 12px rgba(0,0,0,.08),0 0 0 1px rgba(0,0,0,.04);--shadow-lg:0 12px 28px rgba(0,0,0,.12);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#26601a;--fc-warn:#70470e;--fc-danger:#74081f;--fc-info:#113b8e;--fc-aim:#a1518c;--fc-accent-text:#8839ef;--fc-action-hover:#954cf2;--fc-chart-1:#8839ef;--fc-chart-2:#008f7a;--fc-chart-3:#e25d22;--fc-chart-4:#2f7fd6;--fc-chart-5:#b08600;--fc-chart-6:#c4459a}.fc[data-fc-palette=catppuccin][data-fc-mode=dark]{--bg:#1e1e2e;--bg-accent:#232334;--bg-elevated:#313244;--bg-hover:#45475a;--card:#232334;--card-fg:#cdd6f4;--card-hl:rgba(255,255,255,.04);--panel:#1e1e2e;--panel-strong:#313244;--chrome:rgba(30,30,46,.95);--text:#cdd6f4;--text-strong:#ffffff;--muted:#83879b;--muted-strong:#7f849c;--muted-fg:#fff;--border:#45475a;--border-strong:#585b70;--border-hover:#6c7086;--accent:#cba6f7;--accent-fg:#000;--accent-hover:#d8bcff;--accent-subtle:rgba(203,166,247,.15);--accent-glow:rgba(203,166,247,.25);--ring:#cba6f7;--ok:#a6e3a1;--ok-fg:#000;--ok-subtle:rgba(166,227,161,.12);--warn:#f9e2af;--warn-fg:#000;--warn-subtle:rgba(249,226,175,.12);--danger:#f38ba8;--danger-fg:#000;--danger-subtle:rgba(243,139,168,.12);--info:#89b4fa;--info-fg:#000;--aim:#f5c2e7;--aim-fg:#000;--aim-subtle:rgba(245,194,231,.15);--clarify:#f9e2af;--clarify-subtle:rgba(249,226,175,.08);--json-key:#89b4fa;--json-str:#a6e3a1;--json-num:#cba6f7;--json-bool:#f38ba8;--diff-add:rgba(166,227,161,.15);--diff-add-text:#a6e3a1;--diff-del:rgba(243,139,168,.15);--diff-del-text:#f38ba8;--diff-hunk:rgba(137,180,250,.15);--diff-hunk-text:#89b4fa;--diff-meta-text:#cdd6f4;--shadow-sm:0 1px 2px rgba(0,0,0,.3);--shadow-md:0 4px 12px rgba(0,0,0,.35),0 0 0 1px rgba(255,255,255,.02);--shadow-lg:0 12px 28px rgba(0,0,0,.45);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#a6e3a1;--fc-warn:#f9e2af;--fc-danger:#f38ba8;--fc-info:#89b4fa;--fc-aim:#f5c2e7;--fc-accent-text:#cba6f7;--fc-action-hover:#d8bcff;--fc-chart-1:#916cba;--fc-chart-2:#14a87c;--fc-chart-3:#d9682e;--fc-chart-4:#4a90e6;--fc-chart-5:#b08a10;--fc-chart-6:#d0569f}.fc[data-fc-palette=tokyonight][data-fc-mode=light]{--bg:#d5d6db;--bg-accent:#cbccd1;--bg-elevated:#ffffff;--bg-hover:#c4c5ca;--card:#ffffff;--card-fg:#343b58;--card-hl:rgba(0,0,0,.03);--panel:#d5d6db;--panel-strong:#cbccd1;--chrome:rgba(213,214,219,.95);--text:#565a6e;--text-strong:#343b58;--muted:#595c63;--muted-strong:#8389a0;--muted-fg:#000;--border:#c4c5ca;--border-strong:#b4b5ba;--border-hover:#9a9ba0;--accent:#1d60d4;--accent-fg:#fff;--accent-hover:#4090f0;--accent-subtle:rgba(46,125,233,.12);--accent-glow:rgba(46,125,233,.15);--ring:#2e7de9;--ok:#587539;--ok-fg:#fff;--ok-subtle:rgba(88,117,57,.1);--warn:#8f5e15;--warn-fg:#fff;--warn-subtle:rgba(143,94,21,.1);--danger:#f52a65;--danger-fg:#000;--danger-subtle:rgba(245,42,101,.1);--info:#166775;--info-fg:#fff;--aim:#7847bd;--aim-fg:#fff;--aim-subtle:rgba(120,71,189,.12);--clarify:#8f5e15;--clarify-subtle:rgba(143,94,21,.06);--json-key:#166775;--json-str:#587539;--json-num:#7847bd;--json-bool:#f52a65;--diff-add:rgba(88,117,57,.12);--diff-add-text:#3f5a24;--diff-del:rgba(245,42,101,.12);--diff-del-text:#c41a50;--diff-hunk:rgba(22,103,117,.12);--diff-hunk-text:#0e4f5c;--diff-meta-text:#343b58;--shadow-sm:0 1px 2px rgba(0,0,0,.06);--shadow-md:0 4px 12px rgba(0,0,0,.08),0 0 0 1px rgba(0,0,0,.04);--shadow-lg:0 12px 28px rgba(0,0,0,.12);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#354622;--fc-warn:#482f0a;--fc-danger:#871738;--fc-info:#0d3c44;--fc-aim:#7847bd;--fc-accent-text:#1d60d4;--fc-action-hover:#3578c7;--fc-chart-1:#1d60d4;--fc-chart-2:#b08600;--fc-chart-3:#c4459a;--fc-chart-4:#8e48ff;--fc-chart-5:#008f7a;--fc-chart-6:#e25d22}.fc[data-fc-palette=tokyonight][data-fc-mode=dark]{--bg:#1a1b26;--bg-accent:#1e1f2b;--bg-elevated:#24283b;--bg-hover:#2f3347;--card:#1e1f2b;--card-fg:#c0caf5;--card-hl:rgba(255,255,255,.04);--panel:#1a1b26;--panel-strong:#24283b;--chrome:rgba(26,27,38,.95);--text:#a9b1d6;--text-strong:#c0caf5;--muted:#7b83aa;--muted-strong:#737aa2;--muted-fg:#fff;--border:#2f3347;--border-strong:#3b4261;--border-hover:#565f89;--accent:#9fc1ff;--accent-fg:#000;--accent-hover:#90b4ff;--accent-subtle:rgba(122,162,247,.15);--accent-glow:rgba(122,162,247,.25);--ring:#7aa2f7;--ok:#9ece6a;--ok-fg:#000;--ok-subtle:rgba(158,206,106,.12);--warn:#e0af68;--warn-fg:#000;--warn-subtle:rgba(224,175,104,.12);--danger:#f7768e;--danger-fg:#000;--danger-subtle:rgba(247,118,142,.12);--info:#7dcfff;--info-fg:#000;--aim:#bb9af7;--aim-fg:#000;--aim-subtle:rgba(187,154,247,.15);--clarify:#e0af68;--clarify-subtle:rgba(224,175,104,.08);--json-key:#7dcfff;--json-str:#9ece6a;--json-num:#bb9af7;--json-bool:#f7768e;--diff-add:rgba(158,206,106,.15);--diff-add-text:#9ece6a;--diff-del:rgba(247,118,142,.15);--diff-del-text:#f7768e;--diff-hunk:rgba(125,207,255,.15);--diff-hunk-text:#7dcfff;--diff-meta-text:#c0caf5;--shadow-sm:0 1px 2px rgba(0,0,0,.3);--shadow-md:0 4px 12px rgba(0,0,0,.35),0 0 0 1px rgba(255,255,255,.02);--shadow-lg:0 12px 28px rgba(0,0,0,.45);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#9ece6a;--fc-warn:#e0af68;--fc-danger:#f7768e;--fc-info:#7dcfff;--fc-aim:#bb9af7;--fc-accent-text:#9fc1ff;--fc-action-hover:#90b4ff;--fc-chart-1:#587fc8;--fc-chart-2:#b08a10;--fc-chart-3:#d0569f;--fc-chart-4:#9f63ff;--fc-chart-5:#14a87c;--fc-chart-6:#d9682e}.fc[data-fc-palette=gruvbox][data-fc-mode=light]{--bg:#fbf1c7;--bg-accent:#f2e5bc;--bg-elevated:#ffffff;--bg-hover:#ebdbb2;--card:#ffffff;--card-fg:#3c3836;--card-hl:rgba(0,0,0,.03);--panel:#fbf1c7;--panel-strong:#f2e5bc;--chrome:rgba(251,241,199,.95);--text:#504945;--text-strong:#282828;--muted:#76695d;--muted-strong:#7c6f64;--muted-fg:#000;--border:#d5c4a1;--border-strong:#bdae93;--border-hover:#a89984;--accent:#af3a03;--accent-fg:#fff;--accent-hover:#c44a10;--accent-subtle:rgba(175,58,3,.12);--accent-glow:rgba(175,58,3,.15);--ring:#af3a03;--ok:#79740e;--ok-fg:#fff;--ok-subtle:rgba(121,116,14,.1);--warn:#b57614;--warn-fg:#000;--warn-subtle:rgba(181,118,20,.1);--danger:#cc241d;--danger-fg:#fff;--danger-subtle:rgba(204,36,29,.1);--info:#458588;--info-fg:#000;--aim:#8f3f71;--aim-fg:#fff;--aim-subtle:rgba(143,63,113,.12);--clarify:#b57614;--clarify-subtle:rgba(181,118,20,.06);--json-key:#458588;--json-str:#79740e;--json-num:#8f3f71;--json-bool:#cc241d;--diff-add:rgba(121,116,14,.12);--diff-add-text:#5a5508;--diff-del:rgba(204,36,29,.12);--diff-del-text:#9d2017;--diff-hunk:rgba(69,133,136,.12);--diff-hunk-text:#2e6d70;--diff-meta-text:#282828;--shadow-sm:0 1px 2px rgba(0,0,0,.06);--shadow-md:0 4px 12px rgba(0,0,0,.08),0 0 0 1px rgba(0,0,0,.04);--shadow-lg:0 12px 28px rgba(0,0,0,.12);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#494608;--fc-warn:#5a3b0a;--fc-danger:#701410;--fc-info:#284d4f;--fc-aim:#8f3f71;--fc-accent-text:#af3a03;--fc-action-hover:#c44a10;--fc-chart-1:#af3a03;--fc-chart-2:#8e48ff;--fc-chart-3:#008f7a;--fc-chart-4:#2f7fd6;--fc-chart-5:#b08600;--fc-chart-6:#c4459a}.fc[data-fc-palette=gruvbox][data-fc-mode=dark]{--bg:#282828;--bg-accent:#2e2e2e;--bg-elevated:#3c3836;--bg-hover:#504945;--card:#2e2e2e;--card-fg:#ebdbb2;--card-hl:rgba(255,255,255,.05);--panel:#282828;--panel-strong:#3c3836;--chrome:rgba(40,40,40,.95);--text:#ebdbb2;--text-strong:#fbf1c7;--muted:#9c8e80;--muted-strong:#a89984;--muted-fg:#000;--border:#504945;--border-strong:#665c54;--border-hover:#7c6f64;--accent:#ffa44b;--accent-fg:#000;--accent-hover:#ffa040;--accent-subtle:rgba(254,128,25,.15);--accent-glow:rgba(254,128,25,.25);--ring:#fe8019;--ok:#b8bb26;--ok-fg:#000;--ok-subtle:rgba(184,187,38,.12);--warn:#fabd2f;--warn-fg:#000;--warn-subtle:rgba(250,189,47,.12);--danger:#fb4934;--danger-fg:#000;--danger-subtle:rgba(251,73,52,.12);--info:#83a598;--info-fg:#000;--aim:#d3869b;--aim-fg:#000;--aim-subtle:rgba(211,134,155,.15);--clarify:#fabd2f;--clarify-subtle:rgba(250,189,47,.08);--json-key:#83a598;--json-str:#b8bb26;--json-num:#d3869b;--json-bool:#fb4934;--diff-add:rgba(184,187,38,.15);--diff-add-text:#b8bb26;--diff-del:rgba(251,73,52,.15);--diff-del-text:#fb4934;--diff-hunk:rgba(131,165,152,.15);--diff-hunk-text:#83a598;--diff-meta-text:#ebdbb2;--shadow-sm:0 1px 2px rgba(0,0,0,.3);--shadow-md:0 4px 12px rgba(0,0,0,.35),0 0 0 1px rgba(255,255,255,.03);--shadow-lg:0 12px 28px rgba(0,0,0,.45);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#b8bb26;--fc-warn:#fabd2f;--fc-danger:#fc7667;--fc-info:#83a598;--fc-aim:#d996a8;--fc-accent-text:#ffa44b;--fc-action-hover:#ffa040;--fc-chart-1:#bf7b38;--fc-chart-2:#9f63ff;--fc-chart-3:#14a87c;--fc-chart-4:#4a90e6;--fc-chart-5:#b08a10;--fc-chart-6:#d0569f}.fc[data-fc-palette=ice][data-fc-mode=light]{--bg:#f0f9ff;--bg-accent:#e0f2fe;--bg-elevated:#ffffff;--bg-hover:#d4edfc;--card:#ffffff;--card-fg:#0c4a6e;--card-hl:rgba(0,0,0,.03);--panel:#f0f9ff;--panel-strong:#e0f2fe;--chrome:rgba(240,249,255,.95);--text:#475569;--text-strong:#0f172a;--muted:#607086;--muted-strong:#64748b;--muted-fg:#000;--border:#bae6fd;--border-strong:#7dd3fc;--border-hover:#38bdf8;--accent:#007598;--accent-fg:#fff;--accent-hover:#0ea5c9;--accent-subtle:rgba(8,145,178,.12);--accent-glow:rgba(8,145,178,.15);--ring:#0891b2;--ok:#16a34a;--ok-fg:#000;--ok-subtle:rgba(22,163,74,.1);--warn:#a16207;--warn-fg:#fff;--warn-subtle:rgba(161,98,7,.1);--danger:#e11d48;--danger-fg:#fff;--danger-subtle:rgba(225,29,72,.1);--info:#2563eb;--info-fg:#fff;--aim:#7c3aed;--aim-fg:#fff;--aim-subtle:rgba(124,58,237,.12);--clarify:#a16207;--clarify-subtle:rgba(161,98,7,.06);--json-key:#0891b2;--json-str:#16a34a;--json-num:#7c3aed;--json-bool:#e11d48;--diff-add:rgba(13,148,136,.12);--diff-add-text:#0a7a70;--diff-del:rgba(225,29,72,.12);--diff-del-text:#b91c3c;--diff-hunk:rgba(37,99,235,.12);--diff-hunk-text:#1d4ed8;--diff-meta-text:#0f172a;--shadow-sm:0 1px 2px rgba(0,0,0,.06);--shadow-md:0 4px 12px rgba(0,0,0,.08),0 0 0 1px rgba(0,0,0,.04);--shadow-lg:0 12px 28px rgba(0,0,0,.12);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#0d622c;--fc-warn:#503104;--fc-danger:#7c1028;--fc-info:#153988;--fc-aim:#7c3aed;--fc-accent-text:#007598;--fc-action-hover:#0b819d;--fc-chart-1:#007598;--fc-chart-2:#b08600;--fc-chart-3:#c4459a;--fc-chart-4:#8e48ff;--fc-chart-5:#008f7a;--fc-chart-6:#e25d22}.fc[data-fc-palette=ice][data-fc-mode=dark]{--bg:#0f1729;--bg-accent:#131c30;--bg-elevated:#1a2540;--bg-hover:#243050;--card:#131c30;--card-fg:#e2e8f0;--card-hl:rgba(255,255,255,.04);--panel:#0f1729;--panel-strong:#1a2540;--chrome:rgba(15,23,41,.95);--text:#cbd5e1;--text-strong:#f1f5f9;--muted:#72839a;--muted-strong:#94a3b8;--muted-fg:#fff;--border:#1e3050;--border-strong:#2a4060;--border-hover:#3a5070;--accent:#00d4ff;--accent-fg:#000;--accent-hover:#33dfff;--accent-subtle:rgba(0,212,255,.15);--accent-glow:rgba(0,212,255,.25);--ring:#00d4ff;--ok:#22c55e;--ok-fg:#000;--ok-subtle:rgba(34,197,94,.12);--warn:#eab308;--warn-fg:#000;--warn-subtle:rgba(234,179,8,.12);--danger:#f43f5e;--danger-fg:#000;--danger-subtle:rgba(244,63,94,.12);--info:#60a5fa;--info-fg:#000;--aim:#a78bfa;--aim-fg:#000;--aim-subtle:rgba(167,139,250,.15);--clarify:#eab308;--clarify-subtle:rgba(234,179,8,.08);--json-key:#60a5fa;--json-str:#22d3ee;--json-num:#a78bfa;--json-bool:#f43f5e;--diff-add:rgba(34,211,238,.15);--diff-add-text:#22d3ee;--diff-del:rgba(244,63,94,.15);--diff-del-text:#f43f5e;--diff-hunk:rgba(96,165,250,.15);--diff-hunk-text:#60a5fa;--diff-meta-text:#f1f5f9;--shadow-sm:0 1px 2px rgba(0,0,0,.3);--shadow-md:0 4px 12px rgba(0,0,0,.35),0 0 0 1px rgba(255,255,255,.02);--shadow-lg:0 12px 28px rgba(0,0,0,.45);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#22c55e;--fc-warn:#eab308;--fc-danger:#f5506c;--fc-info:#60a5fa;--fc-aim:#a78bfa;--fc-accent-text:#00d4ff;--fc-action-hover:#33dfff;--fc-chart-1:#009fbf;--fc-chart-2:#b08a10;--fc-chart-3:#d0569f;--fc-chart-4:#9f63ff;--fc-chart-5:#14a87c;--fc-chart-6:#d9682e}.fc[data-fc-palette=amoled][data-fc-mode=light]{--bg:#fafafa;--bg-accent:#f2f2f7;--bg-elevated:#ffffff;--bg-hover:#e5e5ea;--card:#ffffff;--card-fg:#1c1c1e;--card-hl:rgba(0,0,0,.03);--panel:#ffffff;--panel-strong:#f2f2f7;--chrome:rgba(255,255,255,.98);--text:#1c1c1e;--text-strong:#000000;--muted:#6f6f74;--muted-strong:#636366;--muted-fg:#000;--border:#d1d1d6;--border-strong:#c7c7cc;--border-hover:#aeaeb2;--accent:#007aff;--accent-fg:#000;--accent-hover:#0a84ff;--accent-subtle:rgba(0,122,255,.12);--accent-glow:rgba(0,122,255,.15);--ring:#007aff;--ok:#34c759;--ok-fg:#000;--ok-subtle:rgba(52,199,89,.1);--warn:#ff9500;--warn-fg:#000;--warn-subtle:rgba(255,149,0,.1);--danger:#ff3b30;--danger-fg:#000;--danger-subtle:rgba(255,59,48,.1);--info:#5ac8fa;--info-fg:#000;--aim:#af52de;--aim-fg:#fff;--aim-subtle:rgba(175,82,222,.12);--clarify:#ff9500;--clarify-subtle:rgba(255,149,0,.06);--json-key:#007aff;--json-str:#248a3d;--json-num:#af52de;--json-bool:#ff3b30;--diff-add:rgba(52,199,89,.12);--diff-add-text:#248a3d;--diff-del:rgba(255,59,48,.12);--diff-del-text:#d70015;--diff-hunk:rgba(0,122,255,.12);--diff-hunk-text:#0040dd;--diff-meta-text:#1c1c1e;--shadow-sm:0 1px 2px rgba(0,0,0,.06);--shadow-md:0 4px 12px rgba(0,0,0,.08),0 0 0 1px rgba(0,0,0,.04);--shadow-lg:0 12px 28px rgba(0,0,0,.12);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#1f7735;--fc-warn:#804a00;--fc-danger:#8c201a;--fc-info:#347491;--fc-aim:#9647bf;--fc-accent-text:#0071ed;--fc-action-hover:#0a84ff;--fc-chart-1:#007aff;--fc-chart-2:#b08600;--fc-chart-3:#c4459a;--fc-chart-4:#8e48ff;--fc-chart-5:#008f7a;--fc-chart-6:#e25d22}.fc[data-fc-palette=amoled][data-fc-mode=dark]{--bg:#000000;--bg-accent:#0a0a0a;--bg-elevated:#111111;--bg-hover:#1a1a1a;--card:#0a0a0a;--card-fg:#e4e4e7;--card-hl:rgba(255,255,255,.04);--panel:#000000;--panel-strong:#111111;--chrome:rgba(0,0,0,.98);--text:#e4e4e7;--text-strong:#ffffff;--muted:#767679;--muted-strong:#48484a;--muted-fg:#fff;--border:#1c1c1e;--border-strong:#2c2c2e;--border-hover:#3a3a3c;--accent:#0a84ff;--accent-fg:#fff;--accent-hover:#409cff;--accent-subtle:rgba(10,132,255,.18);--accent-glow:rgba(10,132,255,.3);--ring:#0a84ff;--ok:#30d158;--ok-fg:#000;--ok-subtle:rgba(48,209,88,.12);--warn:#ffd60a;--warn-fg:#000;--warn-subtle:rgba(255,214,10,.12);--danger:#ff453a;--danger-fg:#000;--danger-subtle:rgba(255,69,58,.12);--info:#64d2ff;--info-fg:#000;--aim:#bf5af2;--aim-fg:#fff;--aim-subtle:rgba(191,90,242,.15);--clarify:#ffd60a;--clarify-subtle:rgba(255,214,10,.08);--json-key:#64d2ff;--json-str:#30d158;--json-num:#bf5af2;--json-bool:#0a84ff;--diff-add:rgba(48,209,88,.15);--diff-add-text:#30d158;--diff-del:rgba(255,69,58,.15);--diff-del-text:#ff453a;--diff-hunk:rgba(10,132,255,.15);--diff-hunk-text:#64d2ff;--diff-meta-text:#e4e4e7;--shadow-sm:none;--shadow-md:0 0 0 1px rgba(255,255,255,.06);--shadow-lg:0 0 0 1px rgba(255,255,255,.08);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#30d158;--fc-warn:#ffd60a;--fc-danger:#ff453a;--fc-info:#64d2ff;--fc-aim:#bf5af2;--fc-accent-text:#0a84ff;--fc-action-hover:#3178c4;--fc-chart-1:#0a84ff;--fc-chart-2:#b08a10;--fc-chart-3:#d0569f;--fc-chart-4:#9f63ff;--fc-chart-5:#14a87c;--fc-chart-6:#d9682e}.fc[data-fc-palette=kiro][data-fc-mode=light]{--bg:#ffffff;--bg-accent:#f5f5f5;--bg-elevated:#ffffff;--bg-hover:#f0f0f0;--card:#ffffff;--card-fg:#19161d;--card-hl:rgba(0,0,0,.03);--panel:#fafafa;--panel-strong:#f5f5f5;--chrome:rgba(255,255,255,.95);--text:#4a464f;--text-strong:#19161d;--muted:#5e5966;--muted-strong:#4a464f;--muted-fg:#fff;--border:#e4e4e7;--border-strong:#d4d4d8;--border-hover:#a1a1aa;--accent:#8e48ff;--accent-fg:#ffffff;--accent-hover:#7a35e0;--accent-subtle:rgba(142,72,255,.12);--accent-glow:rgba(142,72,255,.15);--ring:#8e48ff;--ok:#008543;--ok-fg:#000;--ok-subtle:rgba(0,133,67,.12);--warn:#a38a00;--warn-fg:#000;--warn-subtle:rgba(163,138,0,.1);--danger:#d92544;--danger-fg:#fff;--danger-subtle:rgba(217,37,68,.1);--info:#285092;--info-fg:#000;--aim:#8041e6;--aim-fg:#000;--aim-subtle:rgba(128,65,230,.12);--clarify:#a38a00;--clarify-subtle:rgba(163,138,0,.06);--json-key:#723acc;--json-str:#16a34a;--json-num:#8041e6;--json-bool:#d92544;--diff-add:rgba(22,163,74,.12);--diff-add-text:#15803d;--diff-del:rgba(217,37,68,.12);--diff-del-text:#be123c;--diff-hunk:rgba(128,65,230,.12);--diff-hunk-text:#723acc;--diff-meta-text:#19161d;--shadow-sm:0 1px 2px rgba(0,0,0,.06);--shadow-md:0 4px 12px rgba(0,0,0,.08),0 0 0 1px rgba(0,0,0,.04);--shadow-lg:0 12px 28px rgba(0,0,0,.12);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#005028;--fc-warn:#524500;--fc-danger:#771425;--fc-info:#172e55;--fc-aim:#8041e6;--fc-accent-text:#8e48ff;--fc-action-hover:#7a35e0;--fc-chart-1:#8e48ff;--fc-chart-2:#008f7a;--fc-chart-3:#e25d22;--fc-chart-4:#2f7fd6;--fc-chart-5:#b08600;--fc-chart-6:#c4459a}.fc[data-fc-palette=kiro][data-fc-mode=dark]{--bg:#19161d;--bg-accent:#1c1922;--bg-elevated:#211d25;--bg-hover:#28242e;--card:#211d25;--card-fg:#f2f1f4;--card-hl:rgba(255,255,255,.04);--panel:#211d25;--panel-strong:#28242e;--chrome:rgba(25,22,29,.95);--text:#dcdadf;--text-strong:#f2f1f4;--muted:#938f9b;--muted-strong:#5e5966;--muted-fg:#fff;--border:#352f3d;--border-strong:#4a464f;--border-hover:#5e5966;--accent:#8e48ff;--accent-fg:#ffffff;--accent-hover:#9f63ff;--accent-subtle:rgba(178,127,255,.16);--accent-glow:rgba(142,72,255,.3);--ring:#8e48ff;--ok:#008543;--ok-fg:#000;--ok-subtle:rgba(0,133,67,.15);--warn:#e0b94d;--warn-fg:#000;--warn-subtle:rgba(224,185,77,.12);--danger:#f94359;--danger-fg:#000;--danger-subtle:rgba(249,67,89,.12);--info:#6f9ae0;--info-fg:#000;--aim:#c19aff;--aim-fg:#000;--aim-subtle:rgba(193,154,255,.15);--clarify:#e0b94d;--clarify-subtle:rgba(224,185,77,.08);--json-key:#b07fff;--json-str:#7ee787;--json-num:#c19aff;--json-bool:#f94359;--diff-add:rgba(46,160,67,.15);--diff-add-text:#7ee787;--diff-del:rgba(249,67,89,.15);--diff-del-text:#ffa198;--diff-hunk:rgba(159,99,255,.15);--diff-hunk-text:#b07fff;--diff-meta-text:#e6edf3;--shadow-sm:0 1px 2px rgba(0,0,0,.3);--shadow-md:0 4px 12px rgba(0,0,0,.35),0 0 0 1px rgba(255,255,255,.02);--shadow-lg:0 12px 28px rgba(0,0,0,.45);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#7ee787;--fc-warn:#e0b94d;--fc-danger:#ffa198;--fc-info:#6f9ae0;--fc-aim:#c19aff;--fc-accent-text:#b07fff;--fc-action-hover:#7a35e0;--fc-chart-1:#9f63ff;--fc-chart-2:#14a87c;--fc-chart-3:#d9682e;--fc-chart-4:#4a90e6;--fc-chart-5:#b08a10;--fc-chart-6:#d0569f}.fc[data-fc-palette=intellij][data-fc-mode=light]{--bg:#eff0f2;--bg-accent:#e5e7ea;--bg-elevated:#f7f8fa;--bg-hover:#dcdee2;--card:#f7f8fa;--card-fg:#2b2d30;--card-hl:rgba(0,0,0,.03);--panel:#eff0f2;--panel-strong:#e5e7ea;--chrome:rgba(239,240,242,.95);--text:#5c6370;--text-strong:#2b2d30;--muted:#666b74;--muted-strong:#6f737a;--muted-fg:#fff;--border:#c8cad0;--border-strong:#b0b3ba;--border-hover:#9a9da6;--accent:#5a8fd4;--accent-fg:#000;--accent-hover:#4a7dc0;--accent-subtle:rgba(90,143,212,.12);--accent-glow:rgba(90,143,212,.15);--ring:#5a8fd4;--ok:#369b43;--ok-fg:#000;--ok-subtle:rgba(54,155,67,.1);--warn:#b5a300;--warn-fg:#000;--warn-subtle:rgba(181,163,0,.1);--danger:#db3b3b;--danger-fg:#000;--danger-subtle:rgba(219,59,59,.1);--info:#5a8fd4;--info-fg:#000;--aim:#9333ea;--aim-fg:#000;--aim-subtle:rgba(147,51,234,.12);--clarify:#b5a300;--clarify-subtle:rgba(181,163,0,.06);--json-key:#5a8fd4;--json-str:#369b43;--json-num:#7c3aed;--json-bool:#db3b3b;--diff-add:rgba(54,155,67,.12);--diff-add-text:#15803d;--diff-del:rgba(219,59,59,.12);--diff-del-text:#be123c;--diff-hunk:rgba(90,143,212,.12);--diff-hunk-text:#5a8fd4;--diff-meta-text:#2b2d30;--shadow-sm:0 1px 2px rgba(0,0,0,.06);--shadow-md:0 4px 12px rgba(0,0,0,.08),0 0 0 1px rgba(0,0,0,.04);--shadow-lg:0 12px 28px rgba(0,0,0,.12);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#205d28;--fc-warn:#5a5200;--fc-danger:#782020;--fc-info:#34537b;--fc-aim:#8d31e1;--fc-accent-text:#4974ac;--fc-action-hover:#4a7dc0;--fc-chart-1:#5a8fd4;--fc-chart-2:#b08600;--fc-chart-3:#c4459a;--fc-chart-4:#8e48ff;--fc-chart-5:#008f7a;--fc-chart-6:#e25d22}.fc[data-fc-palette=intellij][data-fc-mode=dark]{--bg:#191a1c;--bg-accent:#1e1f21;--bg-elevated:#222427;--bg-hover:#2e3034;--card:#25272a;--card-fg:#dfe1e5;--card-hl:rgba(255,255,255,.04);--panel:#191a1c;--panel-strong:#25272a;--chrome:rgba(25,26,28,.95);--text:#bcc0cc;--text-strong:#dfe1e5;--muted:#7f848b;--muted-strong:#9da0a8;--muted-fg:#fff;--border:#393b40;--border-strong:#4e5157;--border-hover:#5a5d65;--accent:#4d8ee9;--accent-fg:#000;--accent-hover:#6ba1ed;--accent-subtle:rgba(77,142,233,.15);--accent-glow:rgba(77,142,233,.3);--ring:#4d8ee9;--ok:#5fad65;--ok-fg:#000;--ok-subtle:rgba(95,173,101,.12);--warn:#e6c95c;--warn-fg:#000;--warn-subtle:rgba(230,201,92,.12);--danger:#f75464;--danger-fg:#000;--danger-subtle:rgba(247,84,100,.12);--info:#4d8ee9;--info-fg:#000;--aim:#c084fc;--aim-fg:#000;--aim-subtle:rgba(192,132,252,.15);--clarify:#e6c95c;--clarify-subtle:rgba(230,201,92,.08);--json-key:#6ba1ed;--json-str:#5fad65;--json-num:#c084fc;--json-bool:#f75464;--diff-add:rgba(95,173,101,.15);--diff-add-text:#7ee787;--diff-del:rgba(247,84,100,.15);--diff-del-text:#ffa198;--diff-hunk:rgba(77,142,233,.15);--diff-hunk-text:#6ba1ed;--diff-meta-text:#dfe1e5;--shadow-sm:0 1px 2px rgba(0,0,0,.3);--shadow-md:0 4px 12px rgba(0,0,0,.35),0 0 0 1px rgba(255,255,255,.02);--shadow-lg:0 12px 28px rgba(0,0,0,.45);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#5fad65;--fc-warn:#e6c95c;--fc-danger:#f86a78;--fc-info:#4d8ee9;--fc-aim:#c186fc;--fc-accent-text:#4d8ee9;--fc-action-hover:#6ba1ed;--fc-chart-1:#4d8ee9;--fc-chart-2:#b08a10;--fc-chart-3:#d0569f;--fc-chart-4:#9f63ff;--fc-chart-5:#14a87c;--fc-chart-6:#d9682e}.fc[data-fc-palette=highcontrast][data-fc-mode=light]{--bg:#ffffff;--bg-accent:#f5f5f5;--bg-elevated:#ffffff;--bg-hover:#e8e8e8;--card:#ffffff;--card-fg:#000000;--card-hl:rgba(0,0,0,.05);--panel:#ffffff;--panel-strong:#f0f0f0;--chrome:rgba(255,255,255,.98);--text:#111111;--text-strong:#000000;--muted:#222222;--muted-strong:#111111;--muted-fg:#000;--border:#555555;--border-strong:#333333;--border-hover:#111111;--accent:#0055cc;--accent-fg:#fff;--accent-hover:#0066ee;--accent-subtle:rgba(0,85,204,.15);--accent-glow:rgba(0,85,204,.2);--ring:#0055cc;--ok:#007a1e;--ok-fg:#fff;--ok-subtle:rgba(0,122,30,.12);--warn:#8a6500;--warn-fg:#fff;--warn-subtle:rgba(138,101,0,.12);--danger:#cc0000;--danger-fg:#fff;--danger-subtle:rgba(204,0,0,.12);--info:#0055cc;--info-fg:#fff;--aim:#7b2fbe;--aim-fg:#fff;--aim-subtle:rgba(123,47,190,.12);--clarify:#8a6500;--clarify-subtle:rgba(138,101,0,.08);--json-key:#0055cc;--json-str:#007a1e;--json-num:#7b2fbe;--json-bool:#cc0000;--diff-add:rgba(0,122,30,.15);--diff-add-text:#005a14;--diff-del:rgba(204,0,0,.15);--diff-del-text:#990000;--diff-hunk:rgba(0,85,204,.15);--diff-hunk-text:#003d99;--diff-meta-text:#000000;--shadow-sm:0 1px 2px rgba(0,0,0,.1);--shadow-md:0 4px 12px rgba(0,0,0,.12),0 0 0 1px rgba(0,0,0,.08);--shadow-lg:0 12px 28px rgba(0,0,0,.18);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#004912;--fc-warn:#453200;--fc-danger:#700000;--fc-info:#003176;--fc-aim:#7b2fbe;--fc-accent-text:#0055cc;--fc-action-hover:#0066ee;--fc-chart-1:#0055cc;--fc-chart-2:#b08600;--fc-chart-3:#c4459a;--fc-chart-4:#8e48ff;--fc-chart-5:#008f7a;--fc-chart-6:#e25d22}.fc[data-fc-palette=highcontrast][data-fc-mode=dark]{--bg:#000000;--bg-accent:#0a0a0a;--bg-elevated:#111111;--bg-hover:#222222;--card:#0a0a0a;--card-fg:#ffffff;--card-hl:rgba(255,255,255,.06);--panel:#000000;--panel-strong:#111111;--chrome:rgba(0,0,0,.98);--text:#ffffff;--text-strong:#ffffff;--muted:#dddddd;--muted-strong:#bbbbbb;--muted-fg:#fff;--border:#666666;--border-strong:#999999;--border-hover:#bbbbbb;--accent:#00d4ff;--accent-fg:#000;--accent-hover:#33ddff;--accent-subtle:rgba(0,212,255,.2);--accent-glow:rgba(0,212,255,.35);--ring:#00d4ff;--ok:#00ff41;--ok-fg:#000;--ok-subtle:rgba(0,255,65,.15);--warn:#ffcc00;--warn-fg:#000;--warn-subtle:rgba(255,204,0,.15);--danger:#ff0000;--danger-fg:#000;--danger-subtle:rgba(255,0,0,.15);--info:#00d4ff;--info-fg:#000;--aim:#bf5af2;--aim-fg:#fff;--aim-subtle:rgba(191,90,242,.18);--clarify:#ffcc00;--clarify-subtle:rgba(255,204,0,.1);--json-key:#00d4ff;--json-str:#00ff41;--json-num:#bf5af2;--json-bool:#ffcc00;--diff-add:rgba(0,255,65,.18);--diff-add-text:#00ff41;--diff-del:rgba(255,0,0,.18);--diff-del-text:#ff4444;--diff-hunk:rgba(0,212,255,.18);--diff-hunk-text:#00d4ff;--diff-meta-text:#ffffff;--shadow-sm:none;--shadow-md:0 0 0 1px rgba(255,255,255,.12);--shadow-lg:0 0 0 1px rgba(255,255,255,.18);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#00ff41;--fc-warn:#ffcc00;--fc-danger:#ff0000;--fc-info:#00d4ff;--fc-aim:#bf5af2;--fc-accent-text:#00d4ff;--fc-action-hover:#33ddff;--fc-chart-1:#009fbf;--fc-chart-2:#b08a10;--fc-chart-3:#d0569f;--fc-chart-4:#9f63ff;--fc-chart-5:#14a87c;--fc-chart-6:#d9682e}.fc[data-fc-palette=everforest][data-fc-mode=light]{--bg:#FFFBEF;--bg-accent:#F2EFDF;--bg-elevated:#FFFBEF;--bg-hover:#EDEADA;--card:#FFFBEF;--card-fg:#5C6A72;--card-hl:rgba(92,106,114,.04);--panel:#F2EFDF;--panel-strong:#F2EFDF;--chrome:rgba(255,251,239,.95);--text:#5C6A72;--text-strong:#4A5860;--muted:#687561;--muted-strong:#939F91;--muted-fg:#000;--border:#EDEADA;--border-strong:#E8E5D5;--border-hover:#A6B0A0;--accent:#8DA101;--accent-fg:#000;--accent-hover:#7A8C01;--accent-subtle:rgba(141,161,1,.12);--accent-glow:rgba(141,161,1,.15);--ring:#8DA101;--ok:#8DA101;--ok-fg:#000;--ok-subtle:rgba(141,161,1,.1);--warn:#DFA000;--warn-fg:#000;--warn-subtle:rgba(223,160,0,.1);--danger:#F85552;--danger-fg:#000;--danger-subtle:rgba(248,85,82,.1);--info:#3A94C5;--info-fg:#000;--aim:#DF69BA;--aim-fg:#000;--aim-subtle:rgba(223,105,186,.12);--clarify:#F57D26;--clarify-subtle:rgba(245,125,38,.06);--json-key:#3A94C5;--json-str:#8DA101;--json-num:#DF69BA;--json-bool:#F85552;--diff-add:rgba(141,161,1,.12);--diff-add-text:#6a7a00;--diff-del:rgba(248,85,82,.12);--diff-del-text:#F85552;--diff-hunk:rgba(58,148,197,.12);--diff-hunk-text:#2a7aa5;--diff-meta-text:#5C6A72;--shadow-sm:0 1px 2px rgba(0,0,0,.06);--shadow-md:0 4px 12px rgba(0,0,0,.08),0 0 0 1px rgba(0,0,0,.04);--shadow-lg:0 12px 28px rgba(0,0,0,.12);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#556101;--fc-warn:#705000;--fc-danger:#882f2d;--fc-info:#225672;--fc-aim:#a34d88;--fc-accent-text:#6b7a01;--fc-action-hover:#7a8c01;--fc-chart-1:#869901;--fc-chart-2:#8e48ff;--fc-chart-3:#008f7a;--fc-chart-4:#e25d22;--fc-chart-5:#2f7fd6;--fc-chart-6:#c4459a}.fc[data-fc-palette=everforest][data-fc-mode=dark]{--bg:#1E2326;--bg-accent:#272E33;--bg-elevated:#2E383C;--bg-hover:#374145;--card:#272E33;--card-fg:#D3C6AA;--card-hl:rgba(211,198,170,.06);--panel:#1E2326;--panel-strong:#272E33;--chrome:rgba(30,35,38,.96);--text:#D3C6AA;--text-strong:#E5DCC8;--muted:#838d81;--muted-strong:#859289;--muted-fg:#000;--border:#374145;--border-strong:#414B50;--border-hover:#495156;--accent:#A7C080;--accent-fg:#000;--accent-hover:#83C092;--accent-subtle:rgba(167,192,128,.18);--accent-glow:rgba(167,192,128,.28);--ring:#A7C080;--ok:#A7C080;--ok-fg:#000;--ok-subtle:rgba(167,192,128,.12);--warn:#DBBC7F;--warn-fg:#000;--warn-subtle:rgba(219,188,127,.14);--danger:#E67E80;--danger-fg:#000;--danger-subtle:rgba(230,126,128,.14);--info:#7FBBB3;--info-fg:#000;--aim:#D699B6;--aim-fg:#000;--aim-subtle:rgba(214,153,182,.15);--clarify:#E69875;--clarify-subtle:rgba(230,152,117,.1);--json-key:#7FBBB3;--json-str:#A7C080;--json-num:#D699B6;--json-bool:#E69875;--diff-add:rgba(167,192,128,.18);--diff-add-text:#A7C080;--diff-del:rgba(230,126,128,.18);--diff-del-text:#E67E80;--diff-hunk:rgba(127,187,179,.18);--diff-hunk-text:#7FBBB3;--diff-meta-text:#D3C6AA;--shadow-sm:0 1px 2px rgba(0,0,0,.25);--shadow-md:0 4px 12px rgba(0,0,0,.3),0 0 0 1px rgba(211,198,170,.04);--shadow-lg:0 12px 28px rgba(0,0,0,.4);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#a7c080;--fc-warn:#dbbc7f;--fc-danger:#e88b8d;--fc-info:#7fbbb3;--fc-aim:#d699b6;--fc-accent-text:#a7c080;--fc-action-hover:#83c092;--fc-chart-1:#6f8d35;--fc-chart-2:#9f63ff;--fc-chart-3:#14a87c;--fc-chart-4:#d9682e;--fc-chart-5:#4a90e6;--fc-chart-6:#d0569f}.fc[data-fc-palette=amoled-midnight][data-fc-mode=light]{--bg:#ffffff;--bg-accent:#fafafa;--bg-elevated:#ffffff;--bg-hover:#f4f4f5;--card:#ffffff;--card-fg:#18181b;--card-hl:rgba(0,0,0,.03);--panel:#ffffff;--panel-strong:#fafafa;--chrome:rgba(255,255,255,.92);--text:#18181b;--text-strong:#000000;--muted:#71717a;--muted-strong:#52525b;--muted-fg:#000;--border:#e4e4e7;--border-strong:#d4d4d8;--border-hover:#a1a1aa;--accent:#5e54d9;--accent-fg:#fff;--accent-hover:#4f46c4;--accent-subtle:rgba(94,84,217,.1);--accent-glow:rgba(94,84,217,.18);--ring:#5e54d9;--ok:#059669;--ok-fg:#fff;--ok-subtle:rgba(5,150,105,.1);--warn:#d97706;--warn-fg:#000;--warn-subtle:rgba(217,119,6,.1);--danger:#dc2626;--danger-fg:#fff;--danger-subtle:rgba(220,38,38,.1);--info:#4f46e5;--info-fg:#fff;--aim:#7c3aed;--aim-fg:#fff;--aim-subtle:rgba(124,58,237,.1);--clarify:#d97706;--clarify-subtle:rgba(217,119,6,.08);--json-key:#5e54d9;--json-str:#047857;--json-num:#b45309;--json-bool:#b91c1c;--diff-add:rgba(5,150,105,.12);--diff-add-text:#047857;--diff-del:rgba(220,38,38,.12);--diff-del-text:#b91c1c;--diff-hunk:rgba(94,84,217,.1);--diff-hunk-text:#4f46c4;--diff-meta-text:#52525b;--shadow-sm:0 1px 2px rgba(0,0,0,.06);--shadow-md:0 4px 12px rgba(0,0,0,.08),0 0 0 1px rgba(0,0,0,.04);--shadow-lg:0 12px 28px rgba(0,0,0,.12);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#035a3f;--fc-warn:#6c3c03;--fc-danger:#791515;--fc-info:#2e2985;--fc-aim:#7c3aed;--fc-accent-text:#5e54d9;--fc-action-hover:#4f46c4;--fc-chart-1:#5e54d9;--fc-chart-2:#008f7a;--fc-chart-3:#e25d22;--fc-chart-4:#2f7fd6;--fc-chart-5:#b08600;--fc-chart-6:#c4459a}.fc[data-fc-palette=amoled-midnight][data-fc-mode=dark]{--bg:#000000;--bg-accent:#09090b;--bg-elevated:#121214;--bg-hover:#1a1a1d;--card:#070708;--card-fg:#f4f4f5;--card-hl:rgba(255,255,255,.03);--panel:#000000;--panel-strong:#09090b;--chrome:rgba(0,0,0,.9);--text:#d4d4d8;--text-strong:#ffffff;--muted:#6b6b72;--muted-strong:#a1a1aa;--muted-fg:#fff;--border:#1a1a1d;--border-strong:#27272a;--border-hover:#3f3f46;--accent:#7c73e6;--accent-fg:#fff;--accent-hover:#948df0;--accent-subtle:rgba(124,115,230,.12);--accent-glow:rgba(124,115,230,.25);--ring:#5e54d9;--ok:#10b981;--ok-fg:#000;--ok-subtle:rgba(16,185,129,.1);--warn:#f59e0b;--warn-fg:#000;--warn-subtle:rgba(245,158,11,.1);--danger:#ef4444;--danger-fg:#fff;--danger-subtle:rgba(239,68,68,.1);--info:#6366f1;--info-fg:#fff;--aim:#a855f7;--aim-fg:#fff;--aim-subtle:rgba(168,85,247,.12);--clarify:#f59e0b;--clarify-subtle:rgba(245,158,11,.08);--json-key:#948df0;--json-str:#6ee7b7;--json-num:#fbbf24;--json-bool:#fca5a5;--diff-add:rgba(16,185,129,.12);--diff-add-text:#6ee7b7;--diff-del:rgba(239,68,68,.12);--diff-del-text:#fca5a5;--diff-hunk:rgba(124,115,230,.12);--diff-hunk-text:#948df0;--diff-meta-text:#a1a1aa;--shadow-sm:0 1px 2px rgba(0,0,0,1);--shadow-md:0 4px 12px rgba(0,0,0,.8),0 0 0 1px #1a1a1d;--shadow-lg:0 12px 28px rgba(0,0,0,.9);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#10b981;--fc-warn:#f59e0b;--fc-danger:#ef4444;--fc-info:#6366f1;--fc-aim:#a855f7;--fc-accent-text:#7c73e6;--fc-action-hover:#726db9;--fc-chart-1:#7c73e6;--fc-chart-2:#14a87c;--fc-chart-3:#d9682e;--fc-chart-4:#4a90e6;--fc-chart-5:#b08a10;--fc-chart-6:#d0569f}.fc[data-fc-palette=amoled-grey-calm][data-fc-mode=light]{--bg:#f9fafb;--bg-accent:#f3f4f6;--bg-elevated:#ffffff;--bg-hover:#e5e7eb;--card:#ffffff;--card-fg:#111827;--card-hl:rgba(0,0,0,.03);--panel:#f9fafb;--panel-strong:#ffffff;--chrome:rgba(255,255,255,.9);--text:#1f2933;--text-strong:#000000;--muted:#6b7280;--muted-strong:#374151;--muted-fg:#000;--border:#e5e7eb;--border-strong:#d1d5db;--border-hover:#cbd5e1;--accent:#4b5563;--accent-fg:#fff;--accent-hover:#1f2937;--accent-subtle:rgba(75,85,99,.12);--accent-glow:rgba(75,85,99,.18);--ring:#6b7280;--ok:#16a34a;--ok-fg:#fff;--ok-subtle:rgba(22,163,74,.1);--warn:#ca8a04;--warn-fg:#000;--warn-subtle:rgba(202,138,4,.1);--danger:#dc2626;--danger-fg:#fff;--danger-subtle:rgba(220,38,38,.1);--info:#2563eb;--info-fg:#fff;--aim:#7c3aed;--aim-fg:#fff;--aim-subtle:rgba(124,58,237,.1);--clarify:#ca8a04;--clarify-subtle:rgba(202,138,4,.08);--json-key:#2563eb;--json-str:#16a34a;--json-num:#7c3aed;--json-bool:#dc2626;--diff-add:rgba(34,211,238,.1);--diff-add-text:#0891b2;--diff-del:rgba(244,63,94,.1);--diff-del-text:#be123c;--diff-hunk:rgba(96,165,250,.1);--diff-hunk-text:#2563eb;--diff-meta-text:#111827;--shadow-sm:0 1px 2px rgba(0,0,0,.08);--shadow-md:0 4px 10px rgba(0,0,0,.12);--shadow-lg:0 10px 20px rgba(0,0,0,.15);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#0d622c;--fc-warn:#654502;--fc-danger:#791515;--fc-info:#153988;--fc-aim:#7c3aed;--fc-accent-text:#4b5563;--fc-action-hover:#1f2937;--fc-chart-1:#8e48ff;--fc-chart-2:#008f7a;--fc-chart-3:#e25d22;--fc-chart-4:#2f7fd6;--fc-chart-5:#b08600;--fc-chart-6:#c4459a}.fc[data-fc-palette=amoled-grey-calm][data-fc-mode=dark]{--bg:#000000;--bg-accent:#0a0a0a;--bg-elevated:#111111;--bg-hover:#1a1a1a;--card:#0d0d0d;--card-fg:#e5e7eb;--card-hl:rgba(255,255,255,.03);--panel:#000000;--panel-strong:#111111;--chrome:rgba(0,0,0,.95);--text:#d1d5db;--text-strong:#f9fafb;--muted:#6b7280;--muted-strong:#9ca3af;--muted-fg:#fff;--border:#1f1f1f;--border-strong:#2a2a2a;--border-hover:#3a3a3a;--accent:#9ca3af;--accent-fg:#000;--accent-hover:#cbd5e1;--accent-subtle:rgba(156,163,175,.15);--accent-glow:rgba(156,163,175,.2);--ring:#9ca3af;--ok:#22c55e;--ok-fg:#000;--ok-subtle:rgba(34,197,94,.12);--warn:#eab308;--warn-fg:#000;--warn-subtle:rgba(234,179,8,.12);--danger:#f43f5e;--danger-fg:#fff;--danger-subtle:rgba(244,63,94,.12);--info:#60a5fa;--info-fg:#000;--aim:#a78bfa;--aim-fg:#fff;--aim-subtle:rgba(167,139,250,.12);--clarify:#eab308;--clarify-subtle:rgba(234,179,8,.08);--json-key:#60a5fa;--json-str:#22c55e;--json-num:#a78bfa;--json-bool:#f43f5e;--diff-add:rgba(34,211,238,.12);--diff-add-text:#22d3ee;--diff-del:rgba(244,63,94,.12);--diff-del-text:#f43f5e;--diff-hunk:rgba(96,165,250,.12);--diff-hunk-text:#60a5fa;--diff-meta-text:#f3f4f6;--shadow-sm:0 1px 2px rgba(0,0,0,.6);--shadow-md:0 4px 12px rgba(0,0,0,.7);--shadow-lg:0 12px 28px rgba(0,0,0,.85);--term-magenta:#c678dd;--term-cyan:#56b6c2;--fc-success:#22c55e;--fc-warn:#eab308;--fc-danger:#f43f5e;--fc-info:#60a5fa;--fc-aim:#a78bfa;--fc-accent-text:#9ca3af;--fc-action-hover:#cbd5e1;--fc-chart-1:#9f63ff;--fc-chart-2:#14a87c;--fc-chart-3:#d9682e;--fc-chart-4:#4a90e6;--fc-chart-5:#b08a10;--fc-chart-6:#d0569f}.fc[data-fc-palette=nu-disco][data-fc-mode=light]{--bg:#F8F7F8;--bg-accent:#ECE9EC;--bg-elevated:#FFFFFF;--bg-hover:#E7E4E7;--card:#FFFFFF;--card-fg:#0C001F;--card-hl:rgba(12,0,31,.03);--panel:#F8F7F8;--panel-strong:#ECE9EC;--chrome:rgba(248,247,248,.95);--text:#231934;--text-strong:#0C001F;--muted:#6D6679;--muted-strong:#4D445B;--muted-fg:#fff;--border:#E7E4E7;--border-strong:#CECCD2;--border-hover:#9E99A5;--accent:#B6034B;--accent-fg:#fff;--accent-hover:#E62472;--accent-subtle:rgba(182,3,75,.1);--accent-glow:rgba(182,3,75,.15);--ring:#B6034B;--ok:#009E35;--ok-fg:#000;--ok-subtle:rgba(0,158,53,.1);--warn:#D16100;--warn-fg:#000;--warn-subtle:rgba(209,97,0,.1);--danger:#BD0000;--danger-fg:#fff;--danger-subtle:rgba(189,0,0,.1);--info:#005C8A;--info-fg:#fff;--aim:#4B1E97;--aim-fg:#fff;--aim-subtle:rgba(75,30,151,.1);--clarify:#D16100;--clarify-subtle:rgba(209,97,0,.06);--json-key:#00837F;--json-str:#007A29;--json-num:#B6034B;--json-bool:#BD0000;--diff-add:rgba(0,158,53,.12);--diff-add-text:#007A29;--diff-del:rgba(189,0,0,.12);--diff-del-text:#BD0000;--diff-hunk:rgba(0,131,127,.12);--diff-hunk-text:#006B68;--diff-meta-text:#0C001F;--shadow-sm:0 1px 2px rgba(0,0,0,.06);--shadow-md:0 4px 12px rgba(0,0,0,.08),0 0 0 1px rgba(0,0,0,.04);--shadow-lg:0 12px 28px rgba(0,0,0,.12);--term-magenta:#B6034B;--term-cyan:#00837F;--fc-success:#005f20;--fc-warn:#683000;--fc-danger:#680000;--fc-info:#003550;--fc-aim:#4b1e97;--fc-accent-text:#b6034b;--fc-action-hover:#df236f;--fc-chart-1:#b6034b;--fc-chart-2:#8e48ff;--fc-chart-3:#008f7a;--fc-chart-4:#e25d22;--fc-chart-5:#2f7fd6;--fc-chart-6:#b08600}.fc[data-fc-palette=nu-disco][data-fc-mode=dark]{--bg:#0C001F;--bg-accent:#180D2A;--bg-elevated:#231934;--bg-hover:#322941;--card:#180D2A;--card-fg:#EFEEF0;--card-hl:rgba(255,255,255,.05);--panel:#0C001F;--panel-strong:#180D2A;--chrome:rgba(12,0,31,.95);--text:#EFEEF0;--text-strong:#FFFFFF;--muted:#9E99A5;--muted-strong:#6D6679;--muted-fg:#000;--border:#2C223D;--border-strong:#4D445B;--border-hover:#6D6679;--accent:#FF82B4;--accent-fg:#000;--accent-hover:#FF9DC4;--accent-subtle:rgba(255,130,180,.15);--accent-glow:rgba(255,130,180,.25);--ring:#FF82B4;--ok:#67E591;--ok-fg:#000;--ok-subtle:rgba(103,229,145,.12);--warn:#FFB271;--warn-fg:#000;--warn-subtle:rgba(255,178,113,.12);--danger:#FF7878;--danger-fg:#000;--danger-subtle:rgba(255,120,120,.12);--info:#6BB5FF;--info-fg:#000;--aim:#AD7DFF;--aim-fg:#000;--aim-subtle:rgba(173,125,255,.15);--clarify:#FFF373;--clarify-subtle:rgba(255,243,115,.08);--json-key:#52E7E1;--json-str:#67E591;--json-num:#FF82B4;--json-bool:#FF7878;--diff-add:rgba(103,229,145,.15);--diff-add-text:#67E591;--diff-del:rgba(255,120,120,.15);--diff-del-text:#FF7878;--diff-hunk:rgba(82,231,225,.15);--diff-hunk-text:#52E7E1;--diff-meta-text:#EFEEF0;--shadow-sm:0 1px 2px rgba(0,0,0,.3);--shadow-md:0 4px 12px rgba(0,0,0,.35),0 0 0 1px rgba(255,255,255,.03);--shadow-lg:0 12px 28px rgba(0,0,0,.45);--term-magenta:#FF82B4;--term-cyan:#52E7E1;--fc-success:#67e591;--fc-warn:#ffb271;--fc-danger:#ff7878;--fc-info:#6bb5ff;--fc-aim:#ad7dff;--fc-accent-text:#ff82b4;--fc-action-hover:#ff9dc4;--fc-chart-1:#cc6890;--fc-chart-2:#9f63ff;--fc-chart-3:#14a87c;--fc-chart-4:#d9682e;--fc-chart-5:#4a90e6;--fc-chart-6:#b08a10}", ve = [
  { slug: "emerald", label: "Emerald", emoji: "🌿", light: { bg: "#fafafa", card: "#ffffff", accent: "#047558" }, dark: { bg: "#12141a", card: "#181b22", accent: "#00d492" } },
  { slug: "monokai", label: "Monokai", emoji: "🎨", light: { bg: "#fafaf5", card: "#ffffff", accent: "#467c00" }, dark: { bg: "#272822", card: "#2d2e27", accent: "#a6e22e" } },
  { slug: "solarized", label: "Solarized", emoji: "☀️", light: { bg: "#fdf6e3", card: "#ffffff", accent: "#007b72" }, dark: { bg: "#002b36", card: "#073642", accent: "#7ad8cd" } },
  { slug: "amber", label: "Amber", emoji: "🔥", light: { bg: "#fafafa", card: "#ffffff", accent: "#bb4d00" }, dark: { bg: "#12141a", card: "#181b22", accent: "#ffd230" } },
  { slug: "dracula", label: "Dracula", emoji: "🔮", light: { bg: "#f8f8f2", card: "#ffffff", accent: "#7c3aed" }, dark: { bg: "#282a36", card: "#2d2f3d", accent: "#d5acff" } },
  { slug: "nord", label: "Nord", emoji: "🌊", light: { bg: "#eceff4", card: "#ffffff", accent: "#4a6a98" }, dark: { bg: "#2e3440", card: "#333a47", accent: "#88c0d0" } },
  { slug: "rosepine", label: "Rosé Pine", emoji: "🌹", light: { bg: "#faf4ed", card: "#ffffff", accent: "#d7827e" }, dark: { bg: "#191724", card: "#1f1d2e", accent: "#ebbcba" } },
  { slug: "catppuccin", label: "Catppuccin", emoji: "🐱", light: { bg: "#eff1f5", card: "#ffffff", accent: "#8839ef" }, dark: { bg: "#1e1e2e", card: "#232334", accent: "#cba6f7" } },
  { slug: "tokyonight", label: "Tokyo Night", emoji: "🌃", light: { bg: "#d5d6db", card: "#ffffff", accent: "#1d60d4" }, dark: { bg: "#1a1b26", card: "#1e1f2b", accent: "#9fc1ff" } },
  { slug: "gruvbox", label: "Gruvbox", emoji: "🍦", light: { bg: "#fbf1c7", card: "#ffffff", accent: "#af3a03" }, dark: { bg: "#282828", card: "#2e2e2e", accent: "#ffa44b" } },
  { slug: "ice", label: "Ice", emoji: "🧊", light: { bg: "#f0f9ff", card: "#ffffff", accent: "#007598" }, dark: { bg: "#0f1729", card: "#131c30", accent: "#00d4ff" } },
  { slug: "amoled", label: "AMOLED", emoji: "🖤", light: { bg: "#fafafa", card: "#ffffff", accent: "#007aff" }, dark: { bg: "#000000", card: "#0a0a0a", accent: "#0a84ff" } },
  { slug: "kiro", label: "Kiro", emoji: "👻", light: { bg: "#ffffff", card: "#ffffff", accent: "#8e48ff" }, dark: { bg: "#19161d", card: "#211d25", accent: "#8e48ff" } },
  { slug: "intellij", label: "IntelliJ", emoji: "😶‍🌫️", light: { bg: "#eff0f2", card: "#f7f8fa", accent: "#5a8fd4" }, dark: { bg: "#191a1c", card: "#25272a", accent: "#4d8ee9" } },
  { slug: "highcontrast", label: "High contrast", emoji: "🔆", light: { bg: "#ffffff", card: "#ffffff", accent: "#0055cc" }, dark: { bg: "#000000", card: "#0a0a0a", accent: "#00d4ff" } },
  { slug: "everforest", label: "Everforest", emoji: "🌲", light: { bg: "#FFFBEF", card: "#FFFBEF", accent: "#8DA101" }, dark: { bg: "#1E2326", card: "#272E33", accent: "#A7C080" } },
  { slug: "amoled-midnight", label: "AMOLED Midnight", emoji: "🌌", light: { bg: "#ffffff", card: "#ffffff", accent: "#5e54d9" }, dark: { bg: "#000000", card: "#070708", accent: "#7c73e6" } },
  { slug: "amoled-grey-calm", label: "AMOLED Grey Calm", emoji: "🌑", light: { bg: "#f9fafb", card: "#ffffff", accent: "#4b5563" }, dark: { bg: "#000000", card: "#0d0d0d", accent: "#9ca3af" } },
  { slug: "nu-disco", label: "Nu Disco", emoji: "🪩", light: { bg: "#F8F7F8", card: "#FFFFFF", accent: "#B6034B" }, dark: { bg: "#0C001F", card: "#180D2A", accent: "#FF82B4" } }
], be = "/api/apps/factory-costs", ca = 6e4, _e = (a, n) => new Intl.NumberFormat("en-US", { minimumFractionDigits: a, maximumFractionDigits: n }), G = _e(0, 0), fa = _e(0, 1), na = _e(2, 2), m = (a) => a == null ? "—" : "$" + (Math.abs(a) >= 1e3 ? G.format(a) : na.format(a)), oe = (a) => a >= 100 ? G.format(a) : fa.format(a), V = (a) => G.format(a * 100) + "%", ue = (a) => `${a} ${a === 1 ? "day" : "days"}`;
function Y(a) {
  if (!a) return "—";
  const n = Math.round(a / 6e4);
  if (n < 1) return "<1m";
  if (n < 60) return `${n}m`;
  const f = Math.floor(n / 60);
  return f < 48 ? `${f}h ${n % 60}m` : `${Math.floor(f / 24)}d ${f % 24}h`;
}
const J = (a) => new Date(a * 1e3).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }), Me = (a, n) => `Merge requests are read back to ${new Date(a * 1e3).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}. `, he = (a) => new Date(a * 1e3).toLocaleDateString("en-GB", { day: "2-digit", month: "short" }), da = (a) => (/* @__PURE__ */ new Date(a + "T12:00:00Z")).toLocaleDateString("en-GB", { day: "2-digit", month: "short", timeZone: "UTC" }), ne = (a) => a ? (/* @__PURE__ */ new Date(`${a}T12:00:00`)).toLocaleDateString("en-GB", { day: "2-digit", month: "short" }) : "", Ie = (a) => /^https?:\/\//i.test(a) ? a : void 0;
function oa() {
  return Ue(() => {
    const a = document.documentElement;
    if (a.dataset.mode === "dark" || a.dataset.mode === "light") return a.dataset.mode;
    const n = getComputedStyle(a).colorScheme || "";
    return n.includes("dark") ? "dark" : n.includes("light") ? "light" : /dark/.test(a.dataset.theme || "") ? "dark" : "light";
  });
}
function sa() {
  return Ue(() => {
    const a = document.documentElement.dataset.theme || "", n = a === "dark" || a === "light" ? "emerald" : a.replace(/-(light|dark)$/, "");
    return ve.some((f) => f.slug === n) ? n : "";
  });
}
function Ue(a) {
  const [n, f] = $(a);
  return de(() => {
    const i = new MutationObserver(() => f(a()));
    return i.observe(document.documentElement, { attributes: !0, attributeFilter: ["data-theme", "data-mode", "class", "style"] }), () => i.disconnect();
  }, []), n;
}
const Re = "factory-costs:theme", ia = (a) => a === "host" || a === "factory" || ve.some((n) => n.slug === a);
function la() {
  const [a, n] = $(() => {
    try {
      const i = localStorage.getItem(Re);
      return ia(i) ? i : "host";
    } catch {
      return "host";
    }
  });
  return [a, (i) => {
    n(i);
    try {
      localStorage.setItem(Re, i);
    } catch {
    }
  }];
}
function ga() {
  const a = ke(null), [n, f] = $(0);
  return aa(() => {
    if (!a.current) return;
    const i = new ResizeObserver(([l]) => f(Math.floor(l.contentRect.width)));
    return i.observe(a.current), () => i.disconnect();
  }, []), [a, n];
}
function ba(a) {
  if (a <= 0) return 1;
  const n = Math.pow(10, Math.floor(Math.log10(a))), f = a / n;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * n;
}
const ha = (a, n) => {
  const f = n / 4;
  return "$" + a.toFixed(f < 1 ? 2 : Number.isInteger(f) ? 0 : 1);
};
function S({ tone: a, children: n, title: f, onClick: i, pressed: l }) {
  return i ? /* @__PURE__ */ e("button", { type: "button", className: "fc-chip fc-chip-btn", "data-tone": a, title: f, "aria-pressed": l, onClick: i, children: n }) : /* @__PURE__ */ e("span", { className: "fc-chip", "data-tone": a, title: f, children: n });
}
function ze({ value: a, options: n, onChange: f, label: i }) {
  return /* @__PURE__ */ e("div", { className: "fc-seg", role: "group", "aria-label": i, children: n.map(([l, b]) => /* @__PURE__ */ e("button", { type: "button", "aria-pressed": l === a, onClick: () => f(l), children: b }, String(l))) });
}
const ua = "Needs the code host", Ne = Xe(!1);
function X() {
  return qe(Ne) ? /* @__PURE__ */ e("span", { className: "fc-dash", title: "The first read of the code host has not ended yet", children: "not read yet" }) : /* @__PURE__ */ e("span", { className: "fc-dash", title: "The code host could not be read", children: "needs the code host" });
}
function ma(a) {
  const n = (f, i) => i ? `${f} of ${i}` : "not counted yet";
  return `First read of ${a.repo}: merge requests ${n(a.mrs, a.mrs_total)}, CI records ${n(a.ci, a.ci_total)}.`;
}
function Le(a, n, f) {
  switch (n) {
    case "sign_in":
      return `${a} answered with a sign-in page instead of data (${f}): the sign-in in front of it has expired. Sign in again the way you do for your own work, then press Refresh.`;
    case "token":
      return `${a} refused the token (${f}). It is the radar's read account: check it on Issue Radar EE's Setup page; it may have expired, been revoked, or lack read access to the project.`;
    case "not_found":
      return `${a} does not know the project, or the radar's read account cannot see it (${f}). Check the repository on Issue Radar EE's Setup page.`;
    case "radar":
      return `${f}. Factory Costs reads each repository the way Issue Radar EE does: fix it on the radar's Setup page.`;
    case "timeout":
      return `${a} did not answer in time (${f}). Check that this computer can reach it, then press Refresh.`;
    default:
      return `${f || "It gave no answer"}. Factory Costs reads each repository the way Issue Radar EE does: check it on the radar's Setup page.`;
  }
}
function Oe({ error: a, fix: n }) {
  return /* @__PURE__ */ t(C, { children: [
    a,
    ". ",
    /* @__PURE__ */ e("a", { href: n, children: "Open the repository's app account row" }),
    " (Issue Radar EE)."
  ] });
}
function ae({ label: a, value: n, sub: f }) {
  return /* @__PURE__ */ t("div", { className: "fc-tile", children: [
    /* @__PURE__ */ e("div", { className: "fc-tile-label", children: a }),
    /* @__PURE__ */ e("div", { className: "fc-tile-value", children: n }),
    f && /* @__PURE__ */ e("div", { className: "fc-tile-sub", children: f })
  ] });
}
function Z({ title: a, note: n, actions: f, children: i, className: l = "" }) {
  return /* @__PURE__ */ t("section", { className: `fc-panel ${l}`, "aria-label": a, children: [
    /* @__PURE__ */ t("div", { className: "fc-panel-head", children: [
      /* @__PURE__ */ t("div", { children: [
        /* @__PURE__ */ e("h3", { className: "fc-panel-title", children: a }),
        n && /* @__PURE__ */ e("div", { className: "fc-panel-note", children: n })
      ] }),
      f
    ] }),
    i
  ] });
}
const pa = (a) => {
  const n = /* @__PURE__ */ new Date();
  return n.setHours(12, 0, 0, 0), n.setDate(n.getDate() + a), `${n.getFullYear()}-${String(n.getMonth() + 1).padStart(2, "0")}-${String(n.getDate()).padStart(2, "0")}`;
}, xa = (a) => a === "today" ? 1 : a === "yesterday" ? 2 : a, va = (a) => a === "yesterday" ? pa(-1) : "", ye = (a) => a === "today" ? "today" : a === "yesterday" ? "yesterday" : `in the last ${a} days`, wa = (a) => a === "today" ? "Today" : a === "yesterday" ? "Yesterday" : `${a} days`;
function ka({ d: a, win: n, sel: f, flag: i, onFlag: l, onSetBudget: b }) {
  const h = a.budget_usd;
  if (f) {
    const v = f.kpis.usd, o = (f.breakdown.stage || []).slice(0, 3);
    return /* @__PURE__ */ t("section", { className: "fc-panel fc-burn", "aria-label": `Spend on ${ne(f.day || "")}`, children: [
      /* @__PURE__ */ t("div", { className: "fc-panel-head", children: [
        /* @__PURE__ */ t("h3", { className: "fc-panel-title", children: [
          "Spent on ",
          ne(f.day || "")
        ] }),
        h > 0 && /* @__PURE__ */ e(S, { tone: v > h ? "danger" : "ok", children: v > h ? `Over budget by ${m(v - h)}` : "Within budget" })
      ] }),
      /* @__PURE__ */ e("p", { className: "fc-burn-value", children: m(v) }),
      /* @__PURE__ */ t("div", { className: "fc-burn-sub", children: [
        oe(f.kpis.credits),
        " credits at $",
        a.usd_per_credit,
        " per credit"
      ] }),
      /* @__PURE__ */ t("dl", { className: "fc-facts", children: [
        o.map((F) => /* @__PURE__ */ t(ea, { children: [
          /* @__PURE__ */ e("dt", { children: F.key }),
          /* @__PURE__ */ e("dd", { children: m(F.credits * a.usd_per_credit) })
        ] }, F.key)),
        h > 0 && /* @__PURE__ */ t(C, { children: [
          /* @__PURE__ */ e("dt", { children: "Daily budget" }),
          /* @__PURE__ */ e("dd", { children: m(h) })
        ] })
      ] })
    ] });
  }
  const u = a.kpis, w = n !== "today" && n !== "yesterday", k = n === "yesterday" ? u.usd : u.today_usd, g = h ? k / h : 0, p = u.last_hour_usd;
  let D = "—";
  if (h && n === "today")
    if (u.today_usd >= h) D = "spent";
    else if (p <= 0) D = "no spend in the last hour";
    else {
      const v = a.generated_at + (h - u.today_usd) / p * 3600, o = new Date(a.generated_at * 1e3);
      o.setHours(24, 0, 0, 0), D = v * 1e3 >= o.getTime() ? "past midnight" : J(v);
    }
  const j = a.burn.points.map((v) => v.credits * a.usd_per_credit), x = w && h ? j.filter((v) => v > h).length : 0, y = w ? u.active_days ?? j.length : 1, T = y ? u.usd / y : 0, E = n === "today" ? "Spent today" : n === "yesterday" ? "Spent yesterday" : y < a.window_days ? `Spent, last ${y} of ${a.window_days} days` : `Spent, last ${a.window_days} days`, z = w && y < a.window_days ? `${E}: Factory Costs has records for the last ${ue(y)} only` : E;
  return /* @__PURE__ */ t("section", { className: "fc-panel fc-burn", "aria-label": z, children: [
    /* @__PURE__ */ t("div", { className: "fc-panel-head", children: [
      /* @__PURE__ */ e("h3", { className: "fc-panel-title", children: E }),
      h ? w ? x ? /* @__PURE__ */ t(S, { tone: "danger", onClick: l, pressed: i, title: "Highlight these days on the chart", children: [
        x,
        " of ",
        j.length,
        " days over budget"
      ] }) : /* @__PURE__ */ e(S, { tone: "ok", children: "Every day within budget" }) : /* @__PURE__ */ e(S, { tone: g >= 1 ? "danger" : g >= 0.8 ? "hot" : "ok", children: g >= 1 ? "Over budget" : g >= 0.8 ? "Near budget" : "Within budget" }) : /* @__PURE__ */ e("button", { type: "button", className: "fc-btn", onClick: b, children: "Set a budget" })
    ] }),
    w && y < a.window_days && /* @__PURE__ */ t("p", { className: "fc-bar-meta", children: [
      "Factory Costs has records for the last ",
      ue(y),
      " only: every number on the page covers those days."
    ] }),
    /* @__PURE__ */ e("p", { className: "fc-burn-value", children: m(u.usd) }),
    /* @__PURE__ */ t("div", { className: "fc-burn-sub", children: [
      oe(u.credits),
      " credits at $",
      a.usd_per_credit,
      " per credit"
    ] }),
    h > 0 && /* @__PURE__ */ t(C, { children: [
      /* @__PURE__ */ e(
        "div",
        {
          className: "fc-meter",
          "data-tone": g >= 1 ? "danger" : void 0,
          role: "meter",
          "aria-valuemin": 0,
          "aria-valuemax": h,
          "aria-valuenow": k,
          "aria-label": n === "yesterday" ? "Budget used yesterday" : "Budget used today",
          children: /* @__PURE__ */ e("span", { style: { width: `${Math.min(100, g * 100)}%` } })
        }
      ),
      /* @__PURE__ */ t("div", { className: "fc-meter-legend", children: [
        /* @__PURE__ */ t("span", { children: [
          w ? "Today: " : "",
          V(g),
          " of ",
          m(h)
        ] }),
        /* @__PURE__ */ t("span", { children: [
          m(Math.max(0, h - k)),
          " ",
          n === "yesterday" ? "unspent" : w ? "left today" : "left"
        ] })
      ] })
    ] }),
    /* @__PURE__ */ t("dl", { className: "fc-facts", children: [
      w && /* @__PURE__ */ t(C, { children: [
        /* @__PURE__ */ e("dt", { children: "Average per day" }),
        /* @__PURE__ */ t("dd", { children: [
          m(T),
          " ",
          /* @__PURE__ */ t("span", { className: "fc-bar-meta", children: [
            "over ",
            ue(y)
          ] })
        ] })
      ] }),
      w && u.last7_days != null && u.last7_days < y && u.last7_usd != null && /* @__PURE__ */ t(C, { children: [
        /* @__PURE__ */ t("dt", { children: [
          "Last ",
          u.last7_days,
          " days"
        ] }),
        /* @__PURE__ */ t("dd", { children: [
          m(u.last7_usd / u.last7_days),
          " ",
          /* @__PURE__ */ e("span", { className: "fc-bar-meta", children: "a day" })
        ] })
      ] }),
      h > 0 && /* @__PURE__ */ t(C, { children: [
        /* @__PURE__ */ e("dt", { children: n === "yesterday" ? "Yesterday" : "Today" }),
        /* @__PURE__ */ t("dd", { children: [
          m(k),
          " of ",
          m(h)
        ] })
      ] }),
      !h && w && /* @__PURE__ */ t(C, { children: [
        /* @__PURE__ */ e("dt", { children: "Today" }),
        /* @__PURE__ */ e("dd", { children: m(u.today_usd) })
      ] }),
      n !== "yesterday" && /* @__PURE__ */ t(C, { children: [
        /* @__PURE__ */ e("dt", { children: "Last hour" }),
        /* @__PURE__ */ t("dd", { children: [
          m(p),
          "/h"
        ] })
      ] }),
      h > 0 && n === "today" && /* @__PURE__ */ t(C, { children: [
        /* @__PURE__ */ e("dt", { children: "Budget lasts until" }),
        /* @__PURE__ */ e("dd", { children: D })
      ] })
    ] })
  ] });
}
function ya({ d: a, win: n, day: f = "", flag: i = !1, onPick: l }) {
  var fe, pe, N;
  const [b, h] = ga(), [u, w] = $(null), k = a.usd_per_credit, g = a.burn.step_s === 3600, p = He(() => {
    let r = 0;
    return a.burn.points.map((c) => (r += c.credits * k, { t: c.t, v: c.credits * k, cum: r }));
  }, [a, k]), D = 220, j = 44, x = 12, y = 12, T = 26, E = Math.max(h, 280), z = ((fe = p[0]) == null ? void 0 : fe.t) ?? a.generated_at - 86400, v = g ? n === "yesterday" ? z + 86400 : a.generated_at : (((pe = p.at(-1)) == null ? void 0 : pe.t) ?? 0) + 86400, o = p.at(-1), F = g ? 0 : a.budget_usd, d = (((N = a.daily) == null ? void 0 : N.stage) || []).map((r) => r.day), _ = (r) => d[r] || "", q = (r) => {
    var c, P;
    return Object.entries(((P = (c = a.daily) == null ? void 0 : c.stage) == null ? void 0 : P[r]) || {}).filter(([W, M]) => W !== "day" && typeof M == "number" && M > 0).sort((W, M) => M[1] - W[1]).slice(0, 3).map(([W, M]) => [W, M * k]);
  }, U = ba(Math.max(g ? (o == null ? void 0 : o.cum) ?? 0 : Math.max(0, ...p.map((r) => r.v)), F) * 1.05), L = (r) => j + (r - z) / Math.max(1, v - z) * (E - j - x), B = (r) => y + (1 - r / U) * (D - y - T), te = [0, 0.25, 0.5, 0.75, 1].map((r) => r * U), re = g ? p.filter((r, c) => c === 0 || new Date(r.t * 1e3).getHours() % 6 === 0).map((r) => r.t) : p.filter((r, c) => c % Math.ceil(p.length / 8) === 0).map((r) => r.t), O = p.map((r, c) => `${c ? "L" : "M"}${L(Math.min(r.t + 3600, v))},${B(r.cum)}`).join(" "), se = p.length ? `M${L(z)},${B(0)} L` + O.slice(1) : "", Q = g ? 0 : Math.max(4, (E - j - x) / Math.max(1, p.length) - 6), A = u != null ? p[u] : null, ce = (r) => {
    const c = r.currentTarget.getBoundingClientRect(), P = (r.clientX - c.left) / Math.max(1, c.width);
    if (!g) return Math.max(0, Math.min(p.length - 1, Math.floor(P * p.length)));
    const W = z + P * (v - z);
    let M = 0;
    return p.forEach((I, le) => {
      Math.abs(I.t - W) < Math.abs(p[M].t - W) && (M = le);
    }), M;
  }, me = (r) => {
    p.length && w(ce(r));
  }, ie = g ? n === "yesterday" ? "Spend yesterday" : "Spend today" : "Spend per day", ee = g ? `${m((o == null ? void 0 : o.cum) ?? 0)} spent ${ye(n)}.` : `${p.length} days, ${m(p.reduce((r, c) => r + c.v, 0))} in total.`;
  return /* @__PURE__ */ e(
    Z,
    {
      title: ie,
      note: g ? "Cumulative, hour by hour" : F ? "Red: over the daily budget · click a day to filter the page" : "Click a day to filter the page",
      actions: /* @__PURE__ */ t("div", { className: "fc-legend", "aria-hidden": "true", children: [
        /* @__PURE__ */ t("span", { children: [
          /* @__PURE__ */ e("i", {}),
          g ? "Spent" : "Per day"
        ] }),
        F > 0 && /* @__PURE__ */ t("span", { children: [
          /* @__PURE__ */ e("i", { "data-kind": "over" }),
          "Over budget"
        ] })
      ] }),
      children: /* @__PURE__ */ t("div", { className: "fc-chart", ref: b, children: [
        /* @__PURE__ */ t("svg", { width: E, height: D, role: "img", "aria-label": `${ie}. ${ee}`, children: [
          te.map((r) => /* @__PURE__ */ t("g", { children: [
            /* @__PURE__ */ e("line", { x1: j, x2: E - x, y1: B(r), y2: B(r), className: "fc-gridline", stroke: "var(--fc-grid)" }),
            /* @__PURE__ */ e("text", { x: j - 8, y: B(r) + 4, textAnchor: "end", children: ha(r, U) })
          ] }, r)),
          re.map((r) => {
            const c = !g && f && _(p.findIndex((P) => P.t === r)) === f;
            return /* @__PURE__ */ e("text", { x: L(r) + (g ? 0 : Q / 2), y: D - 6, textAnchor: "middle", className: c ? "fc-tick-on" : void 0, children: g ? J(r) : he(r) }, r);
          }),
          g && se && /* @__PURE__ */ e("path", { d: se, fill: "none", stroke: "var(--fc-accent)", strokeWidth: 2, strokeLinejoin: "round" }),
          g && o && /* @__PURE__ */ e("circle", { cx: L(Math.min(a.generated_at, v)), cy: B(o.cum), r: 4, fill: "var(--fc-accent)", stroke: "var(--fc-surface)", strokeWidth: 2 }),
          !g && p.map((r, c) => {
            const P = F > 0 && r.v > F, W = !!f && _(c) === f, M = f && !W || i && !P || !f && !i && u != null && u !== c;
            return /* @__PURE__ */ e(
              "rect",
              {
                x: L(r.t) + 3,
                y: B(r.v),
                width: Q,
                height: Math.max(0, B(0) - B(r.v)),
                rx: 3,
                fill: P ? "var(--fc-danger)" : c === p.length - 1 ? "var(--fc-accent)" : "var(--fc-chart-1)",
                opacity: M ? 0.3 : 1,
                stroke: W ? "var(--fc-fg)" : "none",
                strokeWidth: 2
              },
              r.t
            );
          }),
          F > 0 && /* @__PURE__ */ t(C, { children: [
            /* @__PURE__ */ e("line", { x1: j, x2: E - x, y1: B(F), y2: B(F), stroke: "var(--fc-danger)", strokeWidth: 1.5, strokeDasharray: "6 4" }),
            /* @__PURE__ */ t("text", { x: j + 6, y: B(F) - 6, textAnchor: "start", className: "fc-budget-label", children: [
              "budget ",
              m(F),
              "/day"
            ] })
          ] }),
          A && g && /* @__PURE__ */ e("line", { x1: L(Math.min(A.t + 3600, v)), x2: L(Math.min(A.t + 3600, v)), y1: y, y2: D - T, stroke: "var(--fc-muted)", strokeDasharray: "2 3" }),
          /* @__PURE__ */ e(
            "rect",
            {
              x: j,
              y,
              width: Math.max(0, E - j - x),
              height: D - y - T,
              fill: "transparent",
              style: { cursor: !g && l ? "pointer" : void 0 },
              onMouseMove: me,
              onMouseLeave: () => w(null),
              onClick: (r) => {
                if (g || !l || !p.length) return;
                const c = ce(r);
                p[c].v > 0 && (l(_(c)), w(null));
              }
            }
          )
        ] }),
        A && /* @__PURE__ */ e("div", { className: "fc-tooltip", style: { left: L(g ? Math.min(A.t + 3600, v) : A.t) + (g ? 0 : Q / 2), top: B(g ? A.cum : A.v) }, children: g ? /* @__PURE__ */ t(C, { children: [
          J(A.t),
          "–",
          J(A.t + 3600),
          " · ",
          /* @__PURE__ */ e("b", { children: m(A.v) }),
          " · ",
          m(A.cum),
          " so far"
        ] }) : /* @__PURE__ */ t(C, { children: [
          /* @__PURE__ */ t("div", { children: [
            /* @__PURE__ */ t("b", { children: [
              he(A.t),
              " · ",
              m(A.v)
            ] }),
            F > 0 && A.v > F ? ` · over by ${m(A.v - F)}` : ""
          ] }),
          q(u).map(([r, c]) => /* @__PURE__ */ t("div", { className: "fc-tip-row", children: [
            /* @__PURE__ */ e("span", { children: r }),
            /* @__PURE__ */ e("span", { children: m(c) })
          ] }, r)),
          l && A.v > 0 && /* @__PURE__ */ e("div", { className: "fc-tip-hint", children: _(u) === f ? "Click to show the whole window" : "Click to filter the page" })
        ] }) }),
        !g && l && /* @__PURE__ */ e("div", { className: "fc-sr", role: "group", "aria-label": "Filter the page to one day", children: p.map((r, c) => r.v > 0 && /* @__PURE__ */ t("button", { type: "button", "aria-pressed": _(c) === f, onClick: () => l(_(c)), children: [
          he(r.t),
          ", ",
          m(r.v)
        ] }, r.t)) }),
        /* @__PURE__ */ t("table", { className: "fc-sr", children: [
          /* @__PURE__ */ e("caption", { children: ie }),
          /* @__PURE__ */ e("thead", { children: /* @__PURE__ */ t("tr", { children: [
            /* @__PURE__ */ e("th", { children: g ? "Hour" : "Day" }),
            /* @__PURE__ */ e("th", { children: "Spend" }),
            /* @__PURE__ */ e("th", { children: "Cumulative" })
          ] }) }),
          /* @__PURE__ */ e("tbody", { children: p.map((r) => /* @__PURE__ */ t("tr", { children: [
            /* @__PURE__ */ e("td", { children: g ? J(r.t) : he(r.t) }),
            /* @__PURE__ */ e("td", { children: m(r.v) }),
            /* @__PURE__ */ e("td", { children: m(r.cum) })
          ] }, r.t)) })
        ] })
      ] })
    }
  );
}
function _a({ rows: a, rate: n, total: f }) {
  const i = Math.max(1e-9, ...a.map((l) => l.credits));
  return a.length ? /* @__PURE__ */ e("ul", { className: "fc-bars", children: a.map((l) => /* @__PURE__ */ t("li", { className: "fc-bar", title: `${l.key}${l.id ? ` (crew id ${l.id})` : ""}: ${oe(l.credits)} credits, ${l.attempts} turns, ${Y(l.ms)} agent time`, children: [
    /* @__PURE__ */ t("span", { className: "fc-bar-label", children: [
      l.key,
      l.folded ? /* @__PURE__ */ t("span", { className: "fc-bar-meta", children: [
        " (",
        l.folded,
        ")"
      ] }) : null
    ] }),
    /* @__PURE__ */ e("span", { className: "fc-bar-track", children: /* @__PURE__ */ e("span", { className: "fc-bar-fill", "data-other": l.key === "Other", style: { width: `${l.credits / i * 100}%`, display: "block" } }) }),
    /* @__PURE__ */ t("span", { className: "fc-bar-value", children: [
      m(l.credits * n),
      " ",
      /* @__PURE__ */ e("span", { className: "fc-bar-meta", children: f ? V(l.credits / f) : "" })
    ] })
  ] }, l.key)) }) : /* @__PURE__ */ e("p", { className: "fc-panel-note", children: "No spend in this window." });
}
const Na = { T1: "small fix", T2: "small addition", T3: "behaviour change", T4: "new concept", T5: "factory rules" };
function ja({ tiers: a, rate: n, unread: f }) {
  const i = qe(Ne);
  if (f) return /* @__PURE__ */ t("p", { className: "fc-panel-note", children: [
    i ? "Not read yet" : ua,
    ": the tiers are its issue labels (tier::1, tier::2 …)."
  ] });
  if (!a.length) return /* @__PURE__ */ e("p", { className: "fc-panel-note", children: "No issue-attributed spend yet. Tiers come from issue labels (tier::1, tier::2 …)." });
  const l = Math.max(1e-9, ...a.map((b) => b.max_credits));
  return /* @__PURE__ */ e("ul", { className: "fc-bars", children: a.map((b) => /* @__PURE__ */ t("li", { className: "fc-bar", title: `${b.tier}: median ${m(b.median_credits * n)}, max ${m(b.max_credits * n)}, ${b.issues} issues`, children: [
    /* @__PURE__ */ t("span", { className: "fc-bar-label", children: [
      /* @__PURE__ */ e("span", { className: "fc-tier", children: b.tier === "untiered" ? "—" : b.tier }),
      " ",
      /* @__PURE__ */ t("span", { className: "fc-bar-meta", children: [
        Na[b.tier] || "no tier label",
        " · n=",
        b.issues
      ] })
    ] }),
    /* @__PURE__ */ t("span", { className: "fc-bar-track", style: { position: "relative" }, children: [
      /* @__PURE__ */ e("span", { className: "fc-bar-fill", style: { width: `${b.median_credits / l * 100}%`, display: "block" } }),
      b.issues > 1 && /* @__PURE__ */ e("span", { "aria-hidden": "true", style: { position: "absolute", top: -2, bottom: -2, left: `calc(${b.max_credits / l * 100}% - 1px)`, width: 2, background: "var(--fc-muted)" } })
    ] }),
    /* @__PURE__ */ e("span", { className: "fc-bar-value", children: m(b.median_credits * n) })
  ] }, b.tier)) });
}
const Fa = (a) => a.merged_mrs.length ? 0 : a.state === "closed" ? 1 : a.state ? 2 : 3, $a = { T1: 1, T2: 2, T3: 3, T4: 4, T5: 5 }, Ca = {
  issue: (a) => a.issue,
  tier: (a) => $a[a.tier] ?? null,
  state: Fa,
  usd: (a) => a.usd,
  credits: (a) => a.credits,
  agent_ms: (a) => a.agent_ms,
  waiting_ms: (a) => a.waiting_ms,
  lead_ms: (a) => a.lead_ms,
  human: (a) => a.human,
  wasted_usd: (a) => a.wasted_usd,
  polling_usd: (a) => a.polling_usd ?? null,
  review_runs: (a) => a.review_runs ?? 0,
  mrs: (a) => a.mrs.length ? Math.min(...a.mrs) : null
}, Ea = {
  issue: "asc",
  tier: "asc",
  state: "asc",
  mrs: "asc",
  usd: "desc",
  credits: "desc",
  agent_ms: "desc",
  waiting_ms: "desc",
  lead_ms: "desc",
  human: "desc",
  wasted_usd: "desc",
  polling_usd: "desc",
  review_runs: "desc"
};
function Da({ rows: a, total: n, onRuns: f, unread: i, repoName: l }) {
  const [b, h] = $({ key: "usd", dir: "desc" }), [u, w] = $(!1), [k, g] = $(!1), p = Ca[b.key], D = (d, _) => {
    const q = p(d), U = p(_);
    if (q === U) return _.usd - d.usd || (d.issue ?? 0) - (_.issue ?? 0);
    if (q === null) return 1;
    if (U === null) return -1;
    const L = typeof q == "string" ? q.localeCompare(String(U)) : q - U;
    return b.dir === "asc" ? L : -L;
  }, j = a.filter((d) => d.issue !== null && !d.review_only).sort(D), x = a.filter((d) => d.issue !== null && d.review_only).sort(D), y = x.reduce((d, _) => d + _.usd, 0), T = a.find((d) => d.issue === null && !d.label), E = a.find((d) => d.issue === null && d.label === "crew patrol"), z = u ? j : j.slice(0, 25), v = (d, _, q = !0) => /* @__PURE__ */ e(
    "th",
    {
      className: q ? "fc-r" : void 0,
      scope: "col",
      "aria-sort": b.key === d ? b.dir === "asc" ? "ascending" : "descending" : "none",
      children: /* @__PURE__ */ t("button", { type: "button", onClick: () => h((U) => U.key === d ? { key: d, dir: U.dir === "asc" ? "desc" : "asc" } : { key: d, dir: Ea[d] }), children: [
        _,
        b.key === d ? b.dir === "asc" ? " ↑" : " ↓" : ""
      ] })
    }
  ), o = (d) => d.review_runs ? /* @__PURE__ */ t("span", { title: `${d.review_runs} AI review ${d.review_runs === 1 ? "run" : "runs"} in CI; the most rounds one reviewer took: ${d.review_rounds ?? 0}${d.review_timed_out ? `; ${d.review_timed_out} cut by the timeout` : ""}`, children: [
    `${d.review_runs} AI ${d.review_runs === 1 ? "review" : "reviews"} · ${d.review_rounds ?? 0} ${d.review_rounds === 1 ? "round" : "rounds"}`,
    d.review_timed_out ? /* @__PURE__ */ t(C, { children: [
      " · ",
      /* @__PURE__ */ t("span", { className: "fc-warn-text", children: [
        d.review_timed_out,
        " timed out"
      ] })
    ] }) : null
  ] }) : /* @__PURE__ */ e("span", { className: "fc-dash", children: "—" }), F = (d) => /* @__PURE__ */ t(
    "tr",
    {
      "data-tone": d.runaway ? "hot" : d.review_only ? "dim" : void 0,
      className: f ? "fc-row-btn" : void 0,
      tabIndex: f ? 0 : void 0,
      title: f ? `Show the runs of #${d.issue}` : void 0,
      onClick: () => f && d.issue != null && f(d),
      onKeyDown: (_) => {
        _.target === _.currentTarget && f && d.issue != null && (_.key === "Enter" || _.key === " ") && (_.preventDefault(), f(d));
      },
      children: [
        /* @__PURE__ */ t("td", { className: "fc-issue", children: [
          l && d.repo && /* @__PURE__ */ t("span", { className: "fc-bar-meta", children: [
            l(d.repo),
            " "
          ] }),
          Ie(d.url) ? /* @__PURE__ */ t("a", { className: "fc-link", href: Ie(d.url), target: "_blank", rel: "noopener noreferrer", title: d.title, onClick: (_) => _.stopPropagation(), children: [
            /* @__PURE__ */ t("span", { className: "fc-num", children: [
              "#",
              d.issue
            ] }),
            " ",
            /* @__PURE__ */ e("span", { className: "fc-title", children: d.title })
          ] }) : /* @__PURE__ */ t(C, { children: [
            /* @__PURE__ */ t("span", { className: "fc-num", children: [
              "#",
              d.issue
            ] }),
            " ",
            /* @__PURE__ */ e("span", { className: "fc-title", title: d.title, children: d.title })
          ] }),
          d.runaway && /* @__PURE__ */ t(C, { children: [
            " ",
            /* @__PURE__ */ e(S, { tone: "hot", title: "More than 2.5x its tier's median cost", children: "runaway" })
          ] }),
          d.incomplete && /* @__PURE__ */ t(C, { children: [
            " ",
            /* @__PURE__ */ e(S, { tone: "warn", title: "A read of one of its merge requests stopped before the end (an error, the time, or the page bound): its cost may be higher", children: "cost may be higher: some merge request data was not read" })
          ] })
        ] }),
        /* @__PURE__ */ e("td", { children: i ? /* @__PURE__ */ e(X, {}) : d.tier ? /* @__PURE__ */ e("span", { className: "fc-tier", children: d.tier }) : /* @__PURE__ */ e("span", { className: "fc-dash", children: "—" }) }),
        /* @__PURE__ */ e("td", { children: i ? /* @__PURE__ */ e(X, {}) : d.merged_mrs.length ? /* @__PURE__ */ e(S, { tone: "ok", children: "merged" }) : d.state === "closed" ? /* @__PURE__ */ e(S, { tone: "ok", children: "closed" }) : d.state ? /* @__PURE__ */ e(S, { children: d.state === "opened" ? "open" : d.state }) : /* @__PURE__ */ e("span", { className: "fc-dash", children: "—" }) }),
        /* @__PURE__ */ e("td", { className: "fc-r", children: /* @__PURE__ */ e("b", { children: m(d.usd) }) }),
        /* @__PURE__ */ e("td", { className: "fc-r fc-reviews", children: o(d) }),
        /* @__PURE__ */ e("td", { className: "fc-r", children: oe(d.credits) }),
        /* @__PURE__ */ e("td", { className: "fc-r", children: Y(d.agent_ms) }),
        /* @__PURE__ */ e("td", { className: "fc-r", children: d.waiting_ms == null && i ? /* @__PURE__ */ e(X, {}) : Y(d.waiting_ms) }),
        /* @__PURE__ */ e("td", { className: "fc-r", children: i ? /* @__PURE__ */ e(X, {}) : Y(d.lead_ms) }),
        /* @__PURE__ */ e("td", { className: "fc-r", children: d.human || /* @__PURE__ */ e("span", { className: "fc-dash", children: "0" }) }),
        /* @__PURE__ */ e("td", { className: "fc-r", children: d.wasted_usd ? m(d.wasted_usd) : /* @__PURE__ */ e("span", { className: "fc-dash", children: "—" }) }),
        /* @__PURE__ */ e("td", { className: "fc-r", title: "Idle polling while this issue waited — not part of its work cost", children: d.polling_usd != null ? m(d.polling_usd) : /* @__PURE__ */ e("span", { className: "fc-dash", children: "—" }) }),
        /* @__PURE__ */ e("td", { className: "fc-num", children: d.mrs.length ? d.mrs.map((_) => "!" + _).join(" ") : /* @__PURE__ */ e("span", { className: "fc-dash", children: "—" }) })
      ]
    },
    d.key ?? d.issue
  );
  return /* @__PURE__ */ t("div", { className: "fc-table-wrap", children: [
    /* @__PURE__ */ t("table", { className: "fc-table", children: [
      /* @__PURE__ */ e("thead", { children: /* @__PURE__ */ t("tr", { children: [
        v("issue", "Issue", !1),
        v("tier", "Tier", !1),
        v("state", "State", !1),
        v("usd", "Cost"),
        v("review_runs", "Reviews"),
        v("credits", "Credits"),
        v("agent_ms", "Agent time"),
        v("waiting_ms", "Waiting"),
        v("lead_ms", "Lead time"),
        v("human", "Human"),
        v("wasted_usd", "Wasted"),
        v("polling_usd", "Polling"),
        v("mrs", "MRs", !1)
      ] }) }),
      /* @__PURE__ */ t("tbody", { children: [
        z.map((d) => F(d)),
        E && /* @__PURE__ */ t("tr", { "data-tone": "dim", children: [
          /* @__PURE__ */ t("td", { colSpan: 3, title: "Idle turns: a crew woke, changed no issue's phase and edited nothing — sweeping the queue, or polling an issue it holds while it waits for CI, approval or the reporter", children: [
            "Crew patrol, idle ",
            /* @__PURE__ */ t("span", { className: "fc-bar-meta", children: [
              "· queue sweeps and polling",
              n ? ` · ${V(E.credits / n)} of spend` : ""
            ] })
          ] }),
          /* @__PURE__ */ e("td", { className: "fc-r", children: m(E.usd) }),
          /* @__PURE__ */ e("td", {}),
          /* @__PURE__ */ e("td", { className: "fc-r", children: oe(E.credits) }),
          /* @__PURE__ */ e("td", { className: "fc-r", children: Y(E.agent_ms) }),
          /* @__PURE__ */ e("td", { className: "fc-r", colSpan: 3 }),
          /* @__PURE__ */ e("td", { className: "fc-r", children: E.wasted_usd ? m(E.wasted_usd) : "—" }),
          /* @__PURE__ */ e("td", {}),
          /* @__PURE__ */ e("td", {})
        ] }),
        T && /* @__PURE__ */ t("tr", { "data-tone": "dim", children: [
          /* @__PURE__ */ t("td", { colSpan: 3, children: [
            "No issue ",
            /* @__PURE__ */ t("span", { className: "fc-bar-meta", children: [
              "· chats, warm-up, gateway background",
              n ? ` · ${V(T.credits / n)} of spend` : ""
            ] })
          ] }),
          /* @__PURE__ */ e("td", { className: "fc-r", children: m(T.usd) }),
          /* @__PURE__ */ e("td", {}),
          /* @__PURE__ */ e("td", { className: "fc-r", children: oe(T.credits) }),
          /* @__PURE__ */ e("td", { className: "fc-r", children: Y(T.agent_ms) }),
          /* @__PURE__ */ e("td", { className: "fc-r", colSpan: 3 }),
          /* @__PURE__ */ e("td", { className: "fc-r", children: T.wasted_usd ? m(T.wasted_usd) : "—" }),
          /* @__PURE__ */ e("td", {}),
          /* @__PURE__ */ e("td", {})
        ] }),
        x.length > 0 && /* @__PURE__ */ t("tr", { "data-tone": "dim", "data-testid": "fc-review-only", children: [
          /* @__PURE__ */ t("td", { colSpan: 3, title: "Issues only the code host's AI review runs reached in this window: no crew turn of theirs was collected here (worked before the window, or by a gateway this page does not read). They are not in Issues worked, the tier medians or the runaway mark.", children: [
            /* @__PURE__ */ t("button", { type: "button", className: "fc-link-btn", "aria-expanded": k, onClick: () => g((d) => !d), children: [
              k ? "Hide" : "Show",
              " ",
              x.length,
              " review-only ",
              x.length === 1 ? "issue" : "issues"
            ] }),
            /* @__PURE__ */ e("span", { className: "fc-bar-meta", children: " · review only, crew spend not collected: only AI review ran here, no crew turn was recorded · the amount is in the total spend · not in Issues worked, the tier medians or the runaway mark" })
          ] }),
          /* @__PURE__ */ e("td", { className: "fc-r", children: m(y) }),
          /* @__PURE__ */ e("td", { colSpan: 9 })
        ] }),
        k && x.map((d) => F(d))
      ] })
    ] }),
    j.length > 25 && /* @__PURE__ */ e("button", { type: "button", className: "fc-btn", style: { marginTop: 8 }, onClick: () => w(!u), children: u ? "Show top 25" : `Show all ${j.length}` })
  ] });
}
function Aa({ stages: a }) {
  const n = a.filter((b) => b.running_ms + b.waiting_ms > 0).sort((b, h) => h.running_ms - b.running_ms || h.waiting_ms - b.waiting_ms).slice(0, 10);
  if (!n.length) return /* @__PURE__ */ e("p", { className: "fc-panel-note", children: "No agent time in this window." });
  const f = Math.max(1, ...n.map((b) => b.running_ms)), i = Math.max(1, ...n.map((b) => b.waiting_ms)), l = (b, h, u) => b > 0 ? /* @__PURE__ */ t("span", { className: "fc-stage-cell", children: [
    /* @__PURE__ */ e("span", { className: "fc-bar-track", style: { height: 7 }, children: /* @__PURE__ */ e(
      "span",
      {
        className: "fc-bar-fill",
        "data-other": u || void 0,
        style: { display: "block", width: `${b / h * 100}%` }
      }
    ) }),
    /* @__PURE__ */ e("span", { className: "fc-bar-value", children: Y(b) })
  ] }) : null;
  return /* @__PURE__ */ t("table", { className: "fc-table fc-stage-table", children: [
    /* @__PURE__ */ e("thead", { children: /* @__PURE__ */ t("tr", { children: [
      /* @__PURE__ */ e("th", { scope: "col", children: "Stage" }),
      /* @__PURE__ */ e("th", { scope: "col", children: "Agent working" }),
      /* @__PURE__ */ e("th", { scope: "col", children: "Waiting" })
    ] }) }),
    /* @__PURE__ */ e("tbody", { children: n.map((b) => /* @__PURE__ */ t("tr", { children: [
      /* @__PURE__ */ e("td", { children: b.stage }),
      /* @__PURE__ */ e("td", { children: l(b.running_ms, f, !1) }),
      /* @__PURE__ */ e("td", { children: l(b.waiting_ms, i, !0) })
    ] }, b.stage)) })
  ] });
}
function Sa({ rows: a, rate: n, onRuns: f }) {
  return a.length ? /* @__PURE__ */ t("table", { className: "fc-table", children: [
    /* @__PURE__ */ e("thead", { children: /* @__PURE__ */ t("tr", { children: [
      /* @__PURE__ */ e("th", { scope: "col", children: "Outcome" }),
      /* @__PURE__ */ e("th", { className: "fc-r", scope: "col", children: "Runs" }),
      /* @__PURE__ */ e("th", { className: "fc-r", scope: "col", children: "Agent time" }),
      /* @__PURE__ */ e("th", { className: "fc-r", scope: "col", children: "Cost" })
    ] }) }),
    /* @__PURE__ */ e("tbody", { children: a.map((i) => /* @__PURE__ */ t(
      "tr",
      {
        className: f ? "fc-row-btn" : void 0,
        tabIndex: f ? 0 : void 0,
        title: f ? `Show the ${i.outcome.replace("_", " ")} runs` : void 0,
        onClick: () => f == null ? void 0 : f(i.outcome),
        onKeyDown: (l) => {
          f && (l.key === "Enter" || l.key === " ") && (l.preventDefault(), f(i.outcome));
        },
        children: [
          /* @__PURE__ */ e("td", { children: /* @__PURE__ */ e(S, { tone: i.outcome === "failed" ? "danger" : "warn", children: i.outcome.replace("_", " ") }) }),
          /* @__PURE__ */ t("td", { className: "fc-r", children: [
            i.attempts,
            " ",
            i.attempts === 1 ? "run" : "runs"
          ] }),
          /* @__PURE__ */ e("td", { className: "fc-r", children: Y(i.ms) }),
          /* @__PURE__ */ e("td", { className: "fc-r", children: i.unmetered >= i.attempts ? /* @__PURE__ */ e("span", { className: "fc-bar-meta", children: "not reported" }) : /* @__PURE__ */ t(C, { children: [
            m(i.credits * n),
            i.unmetered ? /* @__PURE__ */ t("span", { className: "fc-bar-meta", children: [
              " + ",
              i.unmetered,
              " not reported"
            ] }) : null
          ] }) })
        ]
      },
      i.outcome
    )) })
  ] }) : /* @__PURE__ */ e("p", { className: "fc-panel-note", children: "No failed, cancelled or cut-off runs in this window." });
}
const Ta = { subagent: "Subagent", background: "Overhead", cron: "Cron", ci: "CI agent" }, Ba = (a) => a.stage || Ta[a.source] || "Chat";
function Ma({ q: a, days: n, day: f, tz: i, rate: l, onClose: b }) {
  const h = We(), [u, w] = $(null), [k, g] = $(0), [p, D] = $("");
  de(() => {
    let x = !0;
    return w(null), D(""), h.get(`${be}/attempts?days=${n}&tz=${encodeURIComponent(i)}${f ? `&day=${f}` : ""}&${a.query}`).then((y) => {
      x && (w(y.attempts), g(y.total ?? y.attempts.length));
    }).catch((y) => {
      x && D(String(y.message || y));
    }), () => {
      x = !1;
    };
  }, [h, a.query, n, f, i]);
  const j = (u || []).slice().reverse();
  return /* @__PURE__ */ e(
    Z,
    {
      title: a.title,
      note: u ? k > u.length ? `The newest ${u.length} of ${k} runs, newest first` : `${u.length} ${u.length === 1 ? "run" : "runs"}, newest first` : void 0,
      actions: /* @__PURE__ */ e("button", { type: "button", className: "fc-btn", onClick: b, children: "Close" }),
      children: p ? /* @__PURE__ */ e("p", { className: "fc-panel-note", role: "alert", children: p }) : u ? u.length ? /* @__PURE__ */ e("div", { className: "fc-table-wrap", children: /* @__PURE__ */ t("table", { className: "fc-table", children: [
        /* @__PURE__ */ e("thead", { children: /* @__PURE__ */ t("tr", { children: [
          /* @__PURE__ */ e("th", { scope: "col", children: "Ended" }),
          /* @__PURE__ */ e("th", { scope: "col", children: "Issue" }),
          /* @__PURE__ */ e("th", { scope: "col", children: "Stage" }),
          /* @__PURE__ */ e("th", { scope: "col", children: "Outcome" }),
          /* @__PURE__ */ e("th", { className: "fc-r", scope: "col", children: "Agent time" }),
          /* @__PURE__ */ e("th", { className: "fc-r", scope: "col", children: "Cost" })
        ] }) }),
        /* @__PURE__ */ e("tbody", { children: j.map((x) => /* @__PURE__ */ t("tr", { children: [
          /* @__PURE__ */ t("td", { children: [
            he(x.end),
            " ",
            J(x.end)
          ] }),
          /* @__PURE__ */ e("td", { children: x.issue != null ? /* @__PURE__ */ t("span", { className: "fc-num", children: [
            "#",
            x.issue
          ] }) : /* @__PURE__ */ e("span", { className: "fc-dash", children: "—" }) }),
          /* @__PURE__ */ e("td", { children: Ba(x) }),
          /* @__PURE__ */ e("td", { children: x.outcome.replace("_", " ") }),
          /* @__PURE__ */ e("td", { className: "fc-r", children: Y(x.agent_ms) }),
          /* @__PURE__ */ e("td", { className: "fc-r", children: x.metered ? m(x.credits * l) : /* @__PURE__ */ e("span", { className: "fc-bar-meta", children: "not reported" }) })
        ] }, x.id)) })
      ] }) }) : /* @__PURE__ */ e("p", { className: "fc-panel-note", children: "No such run in this window." }) : /* @__PURE__ */ e("p", { className: "fc-panel-note", children: "Loading…" })
    }
  );
}
function Ia({ theme: a, onTheme: n, mode: f, hostPalette: i }) {
  const l = ve.find((u) => u.slug === i), b = { light: { bg: "#F2F4F7", card: "#FFFFFF", accent: "#ED7100" }, dark: { bg: "#111821", card: "#18212C", accent: "#F08A24" } }, h = (u, w, k, g) => /* @__PURE__ */ t(
    "button",
    {
      type: "button",
      role: "radio",
      "aria-checked": a === u,
      className: "fc-theme",
      onClick: () => n(u),
      title: g,
      children: [
        /* @__PURE__ */ t("span", { className: "fc-theme-sw", "aria-hidden": "true", style: k ? { background: k.bg } : void 0, children: [
          /* @__PURE__ */ e("i", { style: k ? { background: k.card } : void 0 }),
          /* @__PURE__ */ e("b", { style: k ? { background: k.accent } : void 0 })
        ] }),
        /* @__PURE__ */ e("span", { className: "fc-theme-label", children: w })
      ]
    },
    u
  );
  return /* @__PURE__ */ t("div", { className: "fc-themes", role: "radiogroup", "aria-label": "Theme", children: [
    h("host", "Kiro Crew theme", l == null ? void 0 : l[f], "Follows the theme picked in Kiro Crew"),
    h("factory", "Factory", b[f], "The orange cost-console look"),
    ve.map((u) => h(u.slug, `${u.emoji} ${u.label}`, u[f]))
  ] });
}
function Ra({ value: a, onSave: n, onClose: f, theme: i, onTheme: l, mode: b, hostPalette: h, focus: u }) {
  const [w, k] = $(a);
  de(() => {
    var F, d;
    if (u !== "budget") return;
    const o = document.getElementById("fc-budget_usd");
    (F = o == null ? void 0 : o.scrollIntoView) == null || F.call(o, { block: "center" }), o == null || o.focus(), (d = o == null ? void 0 : o.select) == null || d.call(o);
  }, [u]);
  const [g, p] = $(""), [D, j] = $(!1), x = Number(w.usd_per_credit), y = Number(w.budget_usd || 0), T = !(x >= 0 && x < 10), E = !(y >= 0), z = (o, F, d, _ = {}) => /* @__PURE__ */ t("div", { className: "fc-field", children: [
    /* @__PURE__ */ e("label", { htmlFor: `fc-${o}`, children: F }),
    /* @__PURE__ */ e(
      "input",
      {
        id: `fc-${o}`,
        value: String(w[o] ?? ""),
        onChange: (q) => k({ ...w, [o]: q.target.value }),
        "aria-describedby": `fc-${o}-hint`,
        ..._
      }
    ),
    /* @__PURE__ */ e("small", { id: `fc-${o}-hint`, children: d })
  ] }), v = async () => {
    j(!0);
    const o = await n({ ...w, usd_per_credit: x, budget_usd: y });
    p(o || "Saved."), j(!1);
  };
  return /* @__PURE__ */ t(Z, { title: "Settings", actions: /* @__PURE__ */ e("button", { type: "button", className: "fc-btn", onClick: f, children: "Close" }), children: [
    /* @__PURE__ */ t("div", { className: "fc-form", children: [
      z(
        "budget_usd",
        "Budget per day (USD)",
        "0 = no budget. The burn panel compares today’s spend with it.",
        { type: "number", min: 0, step: 1, inputMode: "decimal", "aria-invalid": E }
      ),
      z(
        "usd_per_credit",
        "USD per credit",
        "Kiro Power: $200 per 10,000 credits = 0.02.",
        { type: "number", min: 0, max: 10, step: 1e-3, inputMode: "decimal", "aria-invalid": T }
      ),
      /* @__PURE__ */ t("div", { className: "fc-field", children: [
        /* @__PURE__ */ e("span", { className: "fc-field-label", children: "Repositories" }),
        /* @__PURE__ */ t("small", { children: [
          "The repositories Issue Radar EE serves on this gateway. Factory Costs reads each one the way the radar does, with nothing to set here.",
          w.old_connection ? " The code host connection set here before (Forge, Forge URL, Project, Token file) is not used any more." : ""
        ] })
      ] }),
      /* @__PURE__ */ t("div", { className: "fc-field", children: [
        /* @__PURE__ */ e("span", { className: "fc-field-label", children: "Accounts that are not people" }),
        /* @__PURE__ */ t("small", { children: [
          "The factory's own accounts that comment on issues and merge requests (its crews, triager, merger and app account). Issue Radar EE names them for each repository, so nothing is set here, and their comments do not count as a person's.",
          w.old_bot_users ? " The bot accounts typed here before are not used any more." : ""
        ] })
      ] })
    ] }),
    /* @__PURE__ */ t("div", { className: "fc-toolbar", style: { marginTop: 12 }, children: [
      /* @__PURE__ */ e("button", { type: "button", className: "fc-btn fc-btn-primary", disabled: D || T || E, onClick: v, children: D ? "Saving…" : "Save" }),
      g && /* @__PURE__ */ e("span", { role: "status", className: "fc-panel-note", children: g })
    ] }),
    /* @__PURE__ */ t("div", { className: "fc-field", style: { marginTop: 16 }, children: [
      /* @__PURE__ */ e("span", { className: "fc-field-label", children: "Theme" }),
      /* @__PURE__ */ e(Ia, { theme: i, onTheme: l, mode: b, hostPalette: h }),
      /* @__PURE__ */ e("small", { children: "Every built-in Kiro Crew theme, in the current light or dark mode; Factory is the orange cost-console look. Applies at once, saved in this browser." })
    ] })
  ] });
}
function za() {
  return /* @__PURE__ */ t("div", { "aria-busy": "true", "aria-label": "Loading", style: { display: "grid", gap: 16 }, children: [
    /* @__PURE__ */ t("div", { className: "fc-hero", children: [
      /* @__PURE__ */ e("div", { className: "fc-skel", style: { height: 290 } }),
      /* @__PURE__ */ e("div", { className: "fc-skel", style: { height: 290 } })
    ] }),
    /* @__PURE__ */ e("div", { className: "fc-kpis", children: [0, 1, 2, 3, 4].map((a) => /* @__PURE__ */ e("div", { className: "fc-skel", style: { height: 84 } }, a)) }),
    /* @__PURE__ */ e("div", { className: "fc-skel", style: { height: 320 } })
  ] });
}
function La(a, n) {
  const f = a.unattributed;
  if (!f) return "The rest was spent outside any task.";
  const i = (b, h) => h > 0 ? `${b} ${m(h * n)} (${V(a.credits ? h / a.credits : 0)})` : "", l = [
    i("crews that woke, checked the tracker, found nothing to take and stopped:", f.patrol),
    i("your own chats:", f.chat),
    i("helper agents with no task:", f.helpers),
    i("other runs with no task:", f.other)
  ].filter(Boolean);
  return l.length ? `The rest: ${l.join("; ")}.` : "All of the spend was work on a task.";
}
function Oa(a, n) {
  const f = a.reduce((i, l) => i + l.attempts, 0);
  return f ? `${f} ${f === 1 ? "run" : "runs"} failed or ${f === 1 ? "was" : "were"} cut off ${n} · choose a row for its runs` : `None ${n}`;
}
function Pa() {
  var je, Fe, $e, Ce, Ee, De, Ae, Se, Te, Be;
  const a = We(), n = oa(), [f, i] = la(), l = sa(), b = f === "factory" ? void 0 : f === "host" ? l || void 0 : f, [h, u] = $("today"), w = xa(h), k = va(h), [g, p] = $(""), [D, j] = $(!1), [x, y] = $(null), T = (s) => {
    u(s), p(""), j(!1);
  }, E = (s) => {
    j(!1), p((R) => R === s ? "" : s);
  }, [z, v] = $("model"), [o, F] = $(null), [d, _] = $(""), [q, U] = $(null), [L, B] = $(!1), [te, re] = $(null), [O, se] = $(""), Q = ke(!1), A = ke(0), ce = He(() => {
    try {
      return Intl.DateTimeFormat().resolvedOptions().timeZone || "";
    } catch {
      return "";
    }
  }, []), [me, ie] = $(null), ee = Qe(async (s = !1) => {
    if (Q.current && !s || !s && document.visibilityState === "hidden") return;
    Q.current = !0;
    const R = ++A.current;
    try {
      const K = `${be}/summary?days=${w}&tz=${encodeURIComponent(ce)}${O ? `&repo=${encodeURIComponent(O)}` : ""}`, Ve = k ? `${K}&day=${k}` : K, [Ze, we] = await Promise.all([a.get(Ve), g ? a.get(`${K}&day=${g}`) : Promise.resolve(null)]);
      R === A.current && (F(Ze), y(we && we.day === g ? we : null), _(""));
    } catch (K) {
      R === A.current && _(String(K.message || K));
    } finally {
      R === A.current && (Q.current = !1);
    }
  }, [a, w, k, g, ce, O]);
  de(() => {
    ee(!0);
    const s = setInterval(() => ee(), ca);
    return () => clearInterval(s);
  }, [ee]), de(() => {
    a.get(`${be}/settings`).then(U).catch(() => {
    });
  }, [a]);
  const fe = (((je = o == null ? void 0 : o.coverage.repos) == null ? void 0 : je.length) ?? 0) > 0 && !(o != null && o.coverage.repos_reason);
  de(() => {
    O && o && fe && !(o.coverage.repos ?? []).some((s) => s.binding === O) && se("");
  }, [o, O, fe]);
  const pe = async (s) => {
    try {
      return U(await a.put(`${be}/settings`, s)), await ee(!0), "";
    } catch (R) {
      return String(R.message || R);
    }
  }, N = g && x || o, r = N == null ? void 0 : N.kpis, c = N == null ? void 0 : N.coverage, P = g || k ? 1 : (r == null ? void 0 : r.active_days) || w, W = O || (c == null ? void 0 : c.repo) || "", M = W ? ((c == null ? void 0 : c.repos) ?? []).filter((s) => s.binding === W) : (c == null ? void 0 : c.repos) ?? [], I = !!o && fe && (o.coverage.repo ?? "") !== O, le = I || !!o && !d && (o.window_days !== w || (o.day || "") !== k || !!g && (x == null ? void 0 : x.day) !== g), xe = (((Fe = c == null ? void 0 : c.repos) == null ? void 0 : Fe.length) ?? 0) > 1 && !W, Pe = O ? ((Ce = ($e = o == null ? void 0 : o.coverage.repos) == null ? void 0 : $e.find((s) => s.binding === O)) == null ? void 0 : Ce.project) || O : "all repositories", Ke = (c == null ? void 0 : c.forge_first_read) ?? [], ge = !!(c != null && c.forge_unread) && c.forge_cause === "first_read", Ge = !c || I ? null : c.forge ? ge ? /* @__PURE__ */ t(S, { children: [
    c.forge,
    " first read"
  ] }) : c.forge_unread ? /* @__PURE__ */ t(S, { tone: "warn", title: c.forge_error, children: [
    c.forge,
    " not read"
  ] }) : c.forge_error ? /* @__PURE__ */ t(S, { tone: "warn", title: c.forge_error, children: [
    c.forge,
    " partial"
  ] }) : /* @__PURE__ */ t(S, { tone: "ok", children: [
    c.forge,
    " connected"
  ] }) : /* @__PURE__ */ e(S, { title: "No CI time, lead time or approval wait", children: "Forge not configured" }), H = c == null ? void 0 : c.forge_review, Ye = !H || I || ge ? null : /* @__PURE__ */ e(
    S,
    {
      tone: H.no_cost ? "warn" : void 0,
      title: `Over everything the code host read (its whole read window, whatever days are picked): ${H.jobs} of ${H.runs} review runs have a usage record. The amount is those without one at the mean of the recorded runs, and no total on this page includes it. 90% recorded from: the first day from which 9 in 10 runs have a record. Not counted as runs: ${H.short} short (the job skipped itself before a model ran) and ${H.not_started} that never started.`,
      children: H.no_cost ? /* @__PURE__ */ t(C, { children: [
        H.no_cost,
        " of ",
        H.runs,
        " review runs have no cost here",
        H.no_cost_usd != null ? `, about ${m(H.no_cost_usd)} not counted` : "",
        H.full_from ? ` · 90% recorded from ${da(H.full_from)}` : ""
      ] }) : /* @__PURE__ */ t(C, { children: [
        "Review spend from ",
        H.runs,
        " review ",
        H.runs === 1 ? "run" : "runs"
      ] })
    }
  );
  return /* @__PURE__ */ e(Ne.Provider, { value: ge, children: /* @__PURE__ */ t("div", { className: "fc", "data-fc-theme": f === "factory" ? "factory" : "kiro", "data-fc-palette": b, "data-fc-mode": n, style: { display: "flex", flexDirection: "column", flex: 1, minHeight: 0 }, children: [
    /* @__PURE__ */ e("style", { children: ta + ra }),
    /* @__PURE__ */ e(
      Je,
      {
        title: "Factory Costs",
        subtitle: "Kiro credits the factory spends, per task, stage and model",
        actions: /* @__PURE__ */ t("div", { className: "fc-toolbar", children: [
          /* @__PURE__ */ e(ze, { label: "Window", value: h, onChange: T, options: [["today", "Today"], ["yesterday", "Yesterday"], [7, "7 days"], [30, "30 days"]] }),
          (((Ee = o == null ? void 0 : o.coverage.repos) == null ? void 0 : Ee.length) ?? 0) > 1 && /* @__PURE__ */ t("label", { className: "fc-field-label fc-toolbar-field", children: [
            "Repository",
            /* @__PURE__ */ t("select", { value: O, onChange: (s) => se(s.target.value), "aria-label": "Repository", children: [
              /* @__PURE__ */ e("option", { value: "", children: "All repositories" }),
              o.coverage.repos.map((s) => /* @__PURE__ */ e("option", { value: s.binding, children: s.project || s.binding }, s.binding))
            ] })
          ] }),
          g && /* @__PURE__ */ t("span", { className: "fc-daychip", children: [
            ne(g),
            /* @__PURE__ */ e("button", { type: "button", "aria-label": `Show the whole window, not only ${ne(g)}`, onClick: () => p(""), children: "×" })
          ] }),
          /* @__PURE__ */ e(
            "button",
            {
              type: "button",
              className: "fc-btn",
              onClick: () => {
                const s = (o == null ? void 0 : o.coverage.forge_read_at) ?? null;
                a.post(`${be}/refresh`, {}).then(
                  () => (ie(s), ee(!0)),
                  () => _("The gateway did not get the request to read now. Check the connection to the gateway, then press Refresh again.")
                );
              },
              title: "The gateway reads the code hosts by itself every few minutes; Refresh asks it to read now",
              children: "Refresh"
            }
          ),
          /* @__PURE__ */ e("button", { type: "button", className: "fc-btn", "aria-expanded": !!L, onClick: () => B(L ? !1 : "all"), children: "Settings" })
        ] })
      }
    ),
    /* @__PURE__ */ t("div", { className: "fc-page", "data-loading": le || void 0, "aria-busy": le && !d || void 0, children: [
      o && c && r && /* @__PURE__ */ t("div", { className: "fc-toolbar", "aria-label": "Data coverage", children: [
        le && !d && /* @__PURE__ */ t(S, { tone: "warn", children: [
          "Loading ",
          I ? Pe : g ? ne(g) : wa(h),
          "…"
        ] }),
        Ge,
        !I && me != null && c.forge && !ge && c.forge_read_at === me && /* @__PURE__ */ e("span", { role: "status", children: /* @__PURE__ */ t(
          S,
          {
            title: "Refresh asked the gateway to read the code host now; the numbers change once that read has ended",
            children: [
              "Reading ",
              c.forge,
              "…"
            ]
          }
        ) }),
        Ye,
        !I && r.unmetered_attempts > 0 && /* @__PURE__ */ t(
          S,
          {
            tone: "warn",
            onClick: () => re({ title: "Runs that ended before a cost was reported", query: "unmetered=1" }),
            title: "Each of these runs broke off before Kiro reported what it cost: it failed before the model answered, was interrupted or cancelled, or a tool stalled. Their cost is unknown and is not counted in any amount on this page. Choose to list them.",
            children: [
              r.unmetered_attempts,
              " ",
              r.unmetered_attempts === 1 ? "run" : "runs",
              " ended before a cost was reported"
            ]
          }
        ),
        !I && r.credits > 0 && /* @__PURE__ */ t(S, { tone: r.attributed_share < 0.7 ? "warn" : void 0, title: La(r, N.usd_per_credit), children: [
          V(r.attributed_share),
          " of the spend was work on a task"
        ] }),
        !I && !xe && (r.upkeep_credits ?? 0) > 0 && /* @__PURE__ */ t(
          S,
          {
            title: "This repository's design chats (known from Issue Radar's design records) and the chats that set its factory up (from the moment they named the repository), apart from its crews' work. A design chat's runs on an issue are also in the share of work on a task.",
            children: [
              "Setup and factory upkeep ",
              m(r.upkeep_credits * N.usd_per_credit)
            ]
          }
        ),
        !I && xe && (r.no_repo_credits ?? 0) > 0 && /* @__PURE__ */ t(
          S,
          {
            title: "Runs that belong to no repository: chats that are no design chat and named none, their helpers, the gateway's own calls. They are in this total and on no repository's page.",
            children: [
              "No repository ",
              m(r.no_repo_credits * N.usd_per_credit)
            ]
          }
        ),
        !I && /* @__PURE__ */ t("span", { className: "fc-panel-note", title: "When the gateway's last read of the code host ended", children: [
          "Updated ",
          J(c.forge_read_at ?? o.generated_at),
          o.tz !== "UTC" ? ` · ${o.tz}` : ""
        ] })
      ] }),
      d && /* @__PURE__ */ t("div", { className: "fc-banner", "data-tone": "danger", role: "alert", children: [
        /* @__PURE__ */ e("strong", { children: "Refresh failed." }),
        /* @__PURE__ */ t("span", { children: [
          o ? `Showing data${I ? ` of ${o.coverage.repo ? ((Ae = (De = o.coverage.repos) == null ? void 0 : De.find((s) => s.binding === o.coverage.repo)) == null ? void 0 : Ae.project) || o.coverage.repo : "all repositories"}` : ""} from ${J(o.coverage.forge_read_at ?? o.generated_at)}. ` : "",
          d
        ] })
      ] }),
      c && (((Se = c.repos) == null ? void 0 : Se.length) ?? 0) === 0 && c.repos_reason && /* @__PURE__ */ t("div", { className: "fc-banner", role: "status", children: [
        /* @__PURE__ */ e("strong", { children: "No repository to read." }),
        /* @__PURE__ */ t("span", { children: [
          c.repos_reason,
          ". Spend is counted from this gateway's own records; every number that needs the code host says so."
        ] })
      ] }),
      !I && Ke.map((s) => /* @__PURE__ */ t("div", { className: "fc-banner", role: "status", children: [
        /* @__PURE__ */ e("strong", { children: ma(s) }),
        /* @__PURE__ */ e("span", { children: "The gateway reads the code host by itself; this page shows the numbers once the read has ended." })
      ] }, s.repo)),
      c && (((Te = c.repos) == null ? void 0 : Te.length) ?? 0) > 1 && M.filter((s) => s.unread && !s.first_read && (!c.forge_unread || s.fix && !c.forge_fix)).map((s) => /* @__PURE__ */ t("div", { className: "fc-banner", role: "status", children: [
        /* @__PURE__ */ t("strong", { children: [
          s.project || s.binding,
          " could not be read."
        ] }),
        /* @__PURE__ */ t("span", { children: [
          s.fix ? /* @__PURE__ */ e(Oe, { error: s.error, fix: s.fix }) : Le(s.project || s.binding, "radar", s.error),
          " Its tasks show every number that needs the code host as unknown."
        ] })
      ] }, s.binding)),
      (c == null ? void 0 : c.forge_unread) && !ge && !I && /* @__PURE__ */ t("div", { className: "fc-banner", role: "status", children: [
        /* @__PURE__ */ t("strong", { children: [
          c.forge || "The code host",
          " could not be read."
        ] }),
        /* @__PURE__ */ t("span", { children: [
          c.forge_fix ? /* @__PURE__ */ e(Oe, { error: c.forge_error, fix: c.forge_fix }) : c.forge_cause === "radar" && M.some((s) => s.unread) && M.filter((s) => s.unread).every((s) => s.fix) ? "Each repository below says why and where to put it right." : Le(c.forge || "The code host", c.forge_cause || "", c.forge_error),
          " The review agents' spend in CI is not counted in any amount here, and each number that needs the code host says so."
        ] })
      ] }),
      (c == null ? void 0 : c.forge_error) && !c.forge_unread && !I && !xe && /* @__PURE__ */ t("div", { className: "fc-banner", role: "status", children: [
        /* @__PURE__ */ t("strong", { children: [
          c.forge || "Forge",
          " data is partial."
        ] }),
        /* @__PURE__ */ t("span", { children: [
          c.forge_error,
          ". ",
          c.forge_mrs_reach != null && o ? Me(c.forge_mrs_reach, o.generated_at) : "",
          "CI time, lead time, MR links and the review agents' spend in CI may be missing."
        ] })
      ] }),
      (c == null ? void 0 : c.forge_error) && !c.forge_unread && !I && xe && M.filter((s) => s.error && !s.unread).map((s, R, K) => /* @__PURE__ */ t("div", { className: "fc-banner", role: "status", children: [
        /* @__PURE__ */ t("strong", { children: [
          s.project || s.binding,
          ": data is partial."
        ] }),
        /* @__PURE__ */ t("span", { children: [
          s.error,
          ". ",
          /* the reach covers them all: said once, on the last */
          R === K.length - 1 && c.forge_mrs_reach != null && o ? Me(c.forge_mrs_reach, o.generated_at) : "",
          "CI time, lead time, MR links and the review agents' spend in CI may be missing."
        ] })
      ] }, s.binding)),
      L && q && /* @__PURE__ */ e(
        Ra,
        {
          value: q,
          onSave: pe,
          onClose: () => B(!1),
          theme: f,
          onTheme: i,
          mode: n,
          hostPalette: l,
          focus: L === "budget" ? "budget" : void 0
        }
      ),
      te && N && /* @__PURE__ */ e(
        Ma,
        {
          q: O ? { ...te, query: `${te.query}&repo=${encodeURIComponent(O)}` } : te,
          days: w,
          day: g || k,
          tz: ce,
          rate: N.usd_per_credit,
          onClose: () => re(null)
        }
      ),
      !o || !N ? d ? null : /* @__PURE__ */ e(za, {}) : o.kpis.attempts === 0 ? /* @__PURE__ */ e("section", { className: "fc-panel", children: /* @__PURE__ */ t("div", { className: "fc-empty", children: [
        /* @__PURE__ */ e("div", { className: "fc-empty-title", children: "No agent turns in this window" }),
        /* @__PURE__ */ t("div", { children: [
          "Nothing has spent credits ",
          ye(h),
          ". ",
          h === "yesterday" ? "Widen the window." : "Run a task, or widen the window."
        ] }),
        h !== 30 && /* @__PURE__ */ t("button", { type: "button", className: "fc-btn", onClick: () => T(h === 7 ? 30 : 7), children: [
          "Show ",
          h === 7 ? "30" : "7",
          " days"
        ] })
      ] }) }) : /* @__PURE__ */ t(C, { children: [
        /* @__PURE__ */ t("div", { className: "fc-hero", children: [
          /* @__PURE__ */ e(ka, { d: o, win: h, sel: g ? x : null, flag: D, onFlag: () => j((s) => !s), onSetBudget: () => B("budget") }),
          /* @__PURE__ */ e(ya, { d: o, win: h, day: g, flag: D, onPick: E })
        ] }),
        /* @__PURE__ */ t("div", { className: "fc-kpis", children: [
          /* @__PURE__ */ e(
            ae,
            {
              label: "Cost per merged MR",
              value: c.forge_unread || r.merged_mrs === null && c.forge ? /* @__PURE__ */ e(X, {}) : m(r.usd_per_merged_mr),
              sub: c.forge_unread ? "merge requests are read from the code host" : r.merged_mrs === null ? "a repository could not be read" : r.merged_mrs ? `${r.merged_mrs} merged in ${ue(P)} · all spend / merged MRs` : c.forge ? "no MR merged in this window" : "needs the forge"
            }
          ),
          /* @__PURE__ */ e(
            ae,
            {
              label: "Wasted",
              value: /* @__PURE__ */ e("span", { title: "Adds only the runs whose cost was reported; a run that ended before its cost was reported counts as unknown, not as zero", children: m(r.wasted_usd) }),
              sub: `${r.credits ? V(r.wasted_credits / r.credits) : "0%"} of spend · failed or cut-off runs, known costs only`
            }
          ),
          /* @__PURE__ */ e(
            ae,
            {
              label: "Rework",
              value: /* @__PURE__ */ e("span", { title: "AI review runs of a merge request after each reviewer's first run of it, and the crew turns that fixed a review finding or a merge conflict", children: m(r.rework_usd ?? 0) }),
              sub: `${r.usd && r.rework_usd != null ? V(r.rework_usd / r.usd) : "0%"} of spend · review rounds after the first ${m(r.rework_review_usd ?? 0)} · crew fixes ${m(r.rework_crew_usd ?? 0)}`
            }
          ),
          /* @__PURE__ */ e(ae, { label: "Issues worked", value: r.issues, sub: c.forge_unread ? /* @__PURE__ */ t(C, { children: [
            r.resolved_by_crews ?? 0,
            " finished, from the crews' own records · with a merged MR: ",
            /* @__PURE__ */ e(X, {})
          ] }) : `${N.issues.filter((s) => s.merged_mrs.length && !s.review_only).length} with a merged MR${r.review_only_issues ? ` · ${r.review_only_issues} review only, listed apart` : ""}` }),
          /* @__PURE__ */ e(ae, { label: "Agent time", value: Y(r.agent_ms), sub: `${G.format(r.attempts)} turns` }),
          /* @__PURE__ */ e(
            ae,
            {
              label: "Approvals, overrides and messages",
              value: r.human_interventions ?? /* @__PURE__ */ e(X, {}),
              sub: c.forge_unread ? /* @__PURE__ */ t(C, { children: [
                "a person's messages only · approvals and overrides: ",
                /* @__PURE__ */ e(X, {})
              ] }) : `a person's chat messages, MR approvals, and overrides of an AI review (/factory override) · ${ue(P)}`
            }
          ),
          /* @__PURE__ */ e(
            ae,
            {
              label: "Crew patrol, idle",
              value: m(r.patrol_usd ?? 0),
              sub: /* @__PURE__ */ t(C, { children: [
                `${G.format(r.patrol_turns ?? 0)} idle turns (${G.format(r.patrol_timer_turns ?? 0)} by the timer, ${G.format(r.patrol_signal_turns ?? 0)} by a signal, ${G.format(Math.max(0, (r.patrol_turns ?? 0) - (r.patrol_timer_turns ?? 0) - (r.patrol_signal_turns ?? 0)))} other)${r.credits ? ` · ${V((r.patrol_credits ?? 0) / r.credits)} of spend` : ""} · ${G.format(r.stalled_wakes ?? 0)} stalled wakes`,
                N.idle && N.idle.length > 1 && /* @__PURE__ */ t(C, { children: [
                  /* @__PURE__ */ e("br", {}),
                  N.idle.map((s, R) => /* @__PURE__ */ t("span", { className: "fc-bar-meta", children: [
                    R ? " · " : "",
                    s.wait,
                    ": ",
                    m(s.usd)
                  ] }, s.wait))
                ] })
              ] })
            }
          )
        ] }),
        /* @__PURE__ */ t("div", { className: "fc-grid-2", children: [
          /* @__PURE__ */ e(Z, { title: "Cost per task, by tier", note: "Median cost per issue; the tick marks the most expensive one", children: /* @__PURE__ */ e(ja, { tiers: N.tiers, rate: N.usd_per_credit, unread: c.forge_unread }) }),
          /* @__PURE__ */ e(
            Z,
            {
              title: "Where the credits go",
              note: "Top 8, the rest folded into Other",
              actions: /* @__PURE__ */ e(
                ze,
                {
                  label: "Group by",
                  value: z,
                  onChange: v,
                  options: [["model", "Model"], ["stage", "Stage"], ["agent", "Agent"], ["source", "Source"]]
                }
              ),
              children: /* @__PURE__ */ e(_a, { rows: N.breakdown[z], rate: N.usd_per_credit, total: r.credits })
            }
          )
        ] }),
        /* @__PURE__ */ e(Z, { title: "Cost per issue", note: `${r.issues} ${r.issues === 1 ? "issue" : "issues"} · choose a row for its runs · click a column to sort, again to reverse · ${c.forge_unread ? "no row is marked runaway while the tiers are unknown" : "runaway = over 2.5x its tier median"} · Polling = idle time checking the issue while it waited, apart from its work cost · Reviews = AI review runs in CI · rounds = the most runs one reviewer made of one MR · timed out = runs the timeout cut · Human = approvals, overrides and messages, as the tile counts`, children: /* @__PURE__ */ e(
          Da,
          {
            rows: N.issues,
            total: r.credits,
            unread: c.forge_unread,
            repoName: (((Be = c.repos) == null ? void 0 : Be.length) ?? 0) > 1 && !c.repo ? ((s) => {
              var R;
              return ((R = c.repos.find((K) => K.binding === s)) == null ? void 0 : R.project) || s;
            }) : void 0,
            onRuns: (s) => re({ title: `Runs of #${s.issue}`, query: `issue=${encodeURIComponent(s.repo ? s.key ?? String(s.issue) : String(s.issue))}` })
          }
        ) }),
        /* @__PURE__ */ t("div", { className: "fc-grid-2", children: [
          /* @__PURE__ */ e(Z, { title: "Time by stage", note: `Agent working: the agents' own time. Waiting: for CI, for a person's approval, or for the reporter's answer.${c.forge_unread ? " Waiting counts only what the crews recorded: the CI queue and the approvals the code host would add need the code host." : ""}`, children: /* @__PURE__ */ e(Aa, { stages: N.stages }) }),
          /* @__PURE__ */ e(Z, { title: "Failed and cut-off runs", note: Oa(N.outcomes, g ? `on ${ne(g)}` : ye(h)), children: /* @__PURE__ */ e(
            Sa,
            {
              rows: N.outcomes,
              rate: N.usd_per_credit,
              onRuns: (s) => re({ title: `${s.replace("_", " ")} runs`.replace(/^./, (R) => R.toUpperCase()), query: `outcome=${encodeURIComponent(s)}` })
            }
          ) })
        ] }),
        /* @__PURE__ */ t("ul", { className: "fc-coverage", "aria-label": "How these numbers are made", children: [
          /* @__PURE__ */ t("li", { children: [
            G.format(r.attempts),
            " agent turns from ",
            c.sources.join(", ")
          ] }),
          /* @__PURE__ */ t("li", { children: [
            m(N.usd_per_credit),
            " per credit"
          ] }),
          /* @__PURE__ */ t("li", { children: [
            "Days follow ",
            N.tz
          ] }),
          /* @__PURE__ */ t("li", { children: [
            c.radar_events,
            " Issue Radar records"
          ] }),
          /* @__PURE__ */ e("li", { children: "Runs that ended before a cost was reported count as unknown, not zero" })
        ] })
      ] })
    ] })
  ] }) });
}
export {
  Pa as default
};

import streamlit as st
import pandas as pd
import numpy as np
import ioimport streamlit as st
import pandas as pd
import numpy as np
import io
import re
import uuid
import datetime
import plotly.express as px
import plotly.graph_objects as go
 
# ==========================================
# 1. 페이지 설정 및 전역 변수 설정
# ==========================================
st.set_page_config(page_title="Sales Revenue & Price Report", layout="wide")
 
# ---- 보고 기준(통화/수량). 사이드바에서 변경. 내부 계산 열 'Rev. (€)'에 선택한 값이 들어감 ----
MEASURES = {  # 라벨: (원본 열, 표시 배율, 표시 단위, 실제값 단위)
    '매출 (€)': ('Rev. (€)', 1000, 'K.€', '€'),
    '매출 ($)': ('Rev. ($)', 1000, 'K.$', '$'),
    '매출 (₩)': ('Rev. ₩', 1_000_000, 'M.₩', '₩'),
    "수량 (Q'ty)": ("Q'ty", 1, '대', '대'),
}
MEASURE = '매출 (€)'
VALUE_COL, SCALE, UNIT, RAW_UNIT = MEASURES[MEASURE]
IS_QTY = False
 
def U(s):
    """화면/파일에 나가는 문자열의 단위 표기를 현재 보고 기준으로 바꿈 (기본 € 이면 그대로)"""
    if not isinstance(s, str) or MEASURE == '매출 (€)': return s
    s = s.replace('K.€', UNIT).replace('K€', UNIT).replace('€', RAW_UNIT)
    if IS_QTY:
        for o, n in [('Sales Revenue', "Sales Q'ty"), ('Revenue Trend', "Q'ty Trend"), ('Rev. TTL', "Q'ty TTL"),
                     ('매출액', '수량'), ('매출', '수량')]:
            s = s.replace(o, n)
    return s
 
def unitize_fig(fig):
    if fig is None or MEASURE == '매출 (€)': return fig
    if fig.layout.title and fig.layout.title.text: fig.layout.title.text = U(fig.layout.title.text)
    for tr in fig.data:
        if getattr(tr, 'hovertemplate', None): tr.hovertemplate = U(tr.hovertemplate)
        if getattr(tr, 'name', None): tr.name = U(tr.name)
        cd = getattr(tr, 'customdata', None)
        if cd is not None and len(cd) and isinstance(cd[0], str): tr.customdata = [U(x) for x in cd]
    for ax in ('yaxis', 'xaxis'):
        t = getattr(fig.layout, ax).title
        if t and t.text: t.text = U(t.text)
    return fig
 
ACHI_BAND = 0.95          # 달성률 '보합(—)' 표시 하한, 사이드바에서 조정
OTHERS_THRESHOLD = 10000  # Core Biz HYU/KIA 당월 ACT 미만 → Others 합산 (€), 사이드바에서 조정
MONTH_NAMES = {1:'Jan', 2:'Feb', 3:'Mar', 4:'Apr', 5:'May', 6:'Jun', 7:'Jul', 8:'Aug', 9:'Sep', 10:'Oct', 11:'Nov', 12:'Dec'}
BIZ_CONFIG = {"Power": "PE Biz", "Core": "Core Biz"}
 
# ==========================================
# 전역 CSS 주입
# ==========================================
GLOBAL_CSS = """<style>
.block-container { padding: 2rem 3rem; }
h1 { font-size: 1rem !important; margin-bottom: 0.3rem !important; padding-bottom: 0 !important; }
h3 { font-size: 1.1rem !important; margin-top: 0.4rem !important; margin-bottom: 0.3rem !important; color: #002060 !important; }
hr { margin-top: 0.3rem !important; margin-bottom: 0.3rem !important; border: none !important; border-top: 1px solid #d9d9d9 !important; }
div[data-testid="stForm"] { margin-top: 0rem !important; margin-bottom: 0.4rem !important; padding: 1rem !important; }
.table-container { overflow-x: auto; box-shadow: 2px 2px 10px rgba(0,0,0,0.1); margin-bottom: 1rem !important; padding: 2px !important; display: inline-block; width: auto; min-width: 100%; box-sizing: border-box; background-color: white; }
.report-table { border-collapse: collapse !important; font-family: 'Arial', sans-serif; font-size: 12px; width: 100%; background-color: white; margin: 0 !important; border: 2px solid #002060 !important; }
.report-table tr { border-bottom: none !important; }
.report-table td, .report-table th { border-bottom: none !important; border-top: none !important; }
.report-table th, .report-table td { max-width: 250px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.report-table thead th { background-color: #002060 !important; color: white !important; border: 1px solid #8ea9db !important; text-align: center !important; padding: 4px 3px !important; font-weight: 600 !important; font-size: 11.5px !important; position: sticky; top: 0; z-index: 10; }
.report-table td { border: 1px solid #d9d9d9; text-align: center; padding: 4px; vertical-align: middle; }
.report-table .row_heading { color: #002060 !important; text-align: left !important; padding-left: 10px !important; border: 1px solid #d9d9d9 !important; vertical-align: middle !important; font-weight: bold !important; }
.report-table tr.total-row th, .report-table tr.total-row td { background-color: #ffffe0 !important; color: #002060 !important; font-weight: bold !important; border-top: 2px solid #8ea9db !important; border-bottom: 2px solid #8ea9db !important; }
.report-table tr.total-row-hyu th, .report-table tr.total-row-hyu td { background-color: #e6f2ff !important; color: #002060 !important; font-weight: bold !important; border-top: 2px solid #8ea9db !important; border-bottom: 2px solid #8ea9db !important; }
.report-table tr.total-row-kia th, .report-table tr.total-row-kia td { background-color: #ffe6e6 !important; color: #002060 !important; font-weight: bold !important; border-top: 2px solid #8ea9db !important; border-bottom: 2px solid #8ea9db !important; }
.report-table tr.total-row-gm th, .report-table tr.total-row-gm td { background-color: #e6e6e6 !important; color: #002060 !important; font-weight: bold !important; border-top: 2px solid #8ea9db !important; border-bottom: 2px solid #8ea9db !important; }
.report-table tr.total-row-direct th, .report-table tr.total-row-direct td { background-color: #99caff !important; color: #002060 !important; font-weight: bold !important; border-top: 2px solid #8ea9db !important; border-bottom: 2px solid #8ea9db !important; }
.report-table tr.total-row-comm th, .report-table tr.total-row-comm td { background-color: #d0d0d0 !important; color: #002060 !important; font-weight: bold !important; border-top: 2px solid #8ea9db !important; border-bottom: 2px solid #8ea9db !important; }
.report-table thead th .act-hdr { color: #FFFF00 !important; }
.report-table tr.total-row-exrate th, .report-table tr.total-row-exrate td { background-color: #e2efda !important; color: #002060 !important; font-weight: bold !important; border-top: 2px solid #8ea9db !important; border-bottom: 2px solid #8ea9db !important; }
.report-table.biz-table .row_heading { text-align: center !important; padding-left: 4px !important; padding-right: 4px !important; }
.report-table th.level2, .report-table th.level3, .report-table.biz-table th.level2, .report-table.biz-table th.level3 { 
    width: 50px !important; min-width: 50px !important; max-width: 50px !important; padding-left: 2px !important; padding-right: 2px !important; text-align: center !important; font-size: 11px !important; white-space: normal !important; word-break: break-all !important; 
}
.report-table tbody tr { height: 15px !important; max-height: 15px !important; }
.report-table tbody td, .report-table tbody th { height: 15px !important; max-height: 15px !important; padding-top: 0px !important; padding-bottom: 0px !important; line-height: 15px !important; }
</style>"""
st.markdown(GLOBAL_CSS, unsafe_allow_html=True)
 
# ==========================================
# 2. 모든 함수 정의
# ==========================================
def clean_idx_tuple(t):
    """튜플 내의 NaN, None, 'nan' 등을 빈 문자열로 안전하게 정제"""
    res = []
    for x in t:
        if pd.isna(x):
            res.append('')
        else:
            s = str(x).strip()
            res.append('' if s.lower() in ['nan', 'nat', 'none'] else s)
    return tuple(res)
 
def get_trend_highlight_css(table_id):
    return f"<style>#{table_id} thead tr:nth-child(1) th:last-child {{ border-top: 4px solid #c00000 !important; border-left: 4px solid #c00000 !important; border-right: 4px solid #c00000 !important; }} #{table_id} tbody td:last-child {{ border-left: 4px solid #c00000 !important; border-right: 4px solid #c00000 !important; }} #{table_id} tbody tr:last-child td:last-child {{ border-bottom: 4px solid #c00000 !important; }}</style>"
 
def get_dynamic_highlight_css(table_id, df, highlight_phase):
    if not highlight_phase: return ""
    cols = list(df.columns)
    start_col, end_col = -1, -1
    act_col_idx = -1
    level0_cols = []
    
    for i, col in enumerate(cols):
        c0 = col[0] if isinstance(col, tuple) else str(col)
        if not level0_cols or level0_cols[-1] != c0: level0_cols.append(c0)
        
        if c0 == highlight_phase:
            if start_col == -1: start_col = i
            end_col = i
            if isinstance(col, tuple) and len(col) > 1 and col[1] == 'ACT':
                act_col_idx = i
            elif str(col) == 'ACT':
                act_col_idx = i
                
    if start_col == -1: return ""
 
    num_indices = df.index.nlevels
    target_th_row0 = num_indices + level0_cols.index(highlight_phase) + 1
    target_th_row1_start = start_col + 1
    target_th_row1_end = end_col + 1
    td_start = start_col + 1
    td_end = end_col + 1
    
    css = f"<style>\n"
    css += f"#{table_id} thead tr:nth-child(1) th:nth-child({target_th_row0}) {{ border-top: 5px solid #c00000 !important; border-left: 5px solid #c00000 !important; border-right: 5px solid #c00000 !important; }}\n"
    css += f"#{table_id} thead tr:nth-child(2) th:nth-child({target_th_row1_start}) {{ border-left: 5px solid #c00000 !important; }}\n"
    css += f"#{table_id} thead tr:nth-child(2) th:nth-child({target_th_row1_end}) {{ border-right: 5px solid #c00000 !important; }}\n"
    css += f"#{table_id} tbody td:nth-of-type({td_start}) {{ border-left: 5px solid #c00000 !important; }}\n"
    css += f"#{table_id} tbody td:nth-of-type({td_end}) {{ border-right: 5px solid #c00000 !important; }}\n"
    css += f"#{table_id} tbody tr:last-child td:nth-of-type(n+{td_start}):nth-of-type(-n+{td_end}) {{ border-bottom: 5px solid #c00000 !important; }}\n"
    
    # [수정] 현재 구간뿐 아니라 모든 구간(전월·당월·YTD·연간)의 ACT 머리글을 노란색으로
    #  (인라인 span 스타일이 배포 환경에서 빠져도 적용되도록 <style> 규칙으로 지정)
    for i, col in enumerate(cols):
        if (isinstance(col, tuple) and len(col) > 1 and col[1] == 'ACT') or str(col) == 'ACT':
            css += f"#{table_id} thead tr:nth-child(2) th:nth-child({i + 1}), #{table_id} thead tr:nth-child(2) th:nth-child({i + 1}) * {{ color: #FFFF00 !important; }}\n"
 
    css += f"</style>"
    return css
 
def get_numeric_cols(df): 
    return [col for col in df.columns if any(x in str(col) for x in ['FC3', 'FC1', 'ACT', 'ACHI'])]
 
def format_k_val(val):
    if pd.isna(val) or isinstance(val, str) or val == '': return val
    v = val / SCALE
    rounded_int = int(round(v, 0))
    if rounded_int == 0:
        v_rounded = round(v, 2)
        return str(v_rounded) if v_rounded != 0 else "0"
    return f"{rounded_int:,}"
 
def format_percentage_html(val):
    if pd.isna(val) or isinstance(val, str) or val == '': return val
    pct_str = f"{val:.0%}"
    shadow = "text-shadow: 1px 1px 1px rgba(0,0,0,0.3);"
    if ACHI_BAND <= val <= 1.0:
        bar_html = '<span style="display:inline-block; width:9.5px; height:2px; background-color:#404040; vertical-align:middle; margin-bottom:1px; margin-left:3px;"></span>'
        return f'<span style="color: #404040; font-style: italic;">{pct_str} {bar_html}</span>'
    elif val > 1.0: return f'<span style="color: #145A32; font-style: italic;">{pct_str} <span style="{shadow}">▲</span></span>'
    elif val > 0: return f'<span style="color: #B03A2E; font-style: italic;">{pct_str} <span style="{shadow}">▼</span></span>'
    return f'<span style="font-style: italic;">{pct_str}</span>'
 
def format_percentage_html_no_trend(val):
    if pd.isna(val) or isinstance(val, str) or val == '': return val
    return f'<span style="color: #000000; font-weight: bold; font-style: italic;">{val:.0%}</span>'
 
def apply_common_styles(styler, apply_hkmc_color=False, is_export=False):
    imp = "" if is_export else " !important"
    def style_row(row):
        row_str = str(row.name)
        base = ''
        if 'HYU_소계' in row_str: base = f'background-color: #e6f2ff{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
        elif 'KIA_소계' in row_str: base = f'background-color: #ffe6e6{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
        elif 'GM_소계' in row_str: base = f'background-color: #e6e6e6{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
        elif 'DIRECT_Subtotal_숨김' in row_str: base = f'background-color: #e6f2ff{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
        elif 'COMM_Subtotal_숨김' in row_str: base = f'background-color: #f2f2f2{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
        elif 'Unknown_Subtotal_숨김' in row_str: base = f'background-color: #ffffe0{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
        elif 'EX-RATE' in row_str: base = f'background-color: #e2efda{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
        elif 'GRAND_TOTAL_MERGE' in row_str or any(k in row_str for k in ['TTL', 'Total', '소계']): base = f'background-color: #ffffe0{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
        return [base] * len(row)
    
    styler.apply(style_row, axis=1)
    
    if hasattr(styler, 'apply_index'):
        def style_row_index(idx):
            res = []
            for label in idx:
                l = str(label)
                if 'HYU_소계' in l: res.append(f'background-color: #e6f2ff{imp}; color: #e6f2ff; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;')
                elif 'KIA_소계' in l: res.append(f'background-color: #ffe6e6{imp}; color: #ffe6e6; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;')
                elif 'GM_소계' in l: res.append(f'background-color: #e6e6e6{imp}; color: #e6e6e6; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;')
                elif 'DIRECT_Subtotal_숨김' in l: res.append(f'background-color: #e6f2ff{imp}; color: #e6f2ff; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;')
                elif 'COMM_Subtotal_숨김' in l: res.append(f'background-color: #f2f2f2{imp}; color: #f2f2f2; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;')
                elif 'Unknown_Subtotal_숨김' in l: res.append(f'background-color: #ffffe0{imp}; color: #ffffe0; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;')
                elif 'EX-RATE' in l: res.append(f'background-color: #e2efda{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;')
                elif 'GRAND_TOTAL_MERGE' in l or any(k in l for k in ['TTL', 'Total', '소계']): res.append(f'background-color: #ffffe0{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;')
                else: res.append('')
            return res
        styler.apply_index(style_row_index, axis=0)
    else:
        def highlight_total_index(val):
            l = str(val)
            if 'HYU_소계' in l: return f'background-color: #e6f2ff{imp}; color: #e6f2ff; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
            elif 'KIA_소계' in l: return f'background-color: #ffe6e6{imp}; color: #ffe6e6; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
            elif 'GM_소계' in l: return f'background-color: #e6e6e6{imp}; color: #e6e6e6; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
            elif 'DIRECT_Subtotal_숨김' in l: return f'background-color: #e6f2ff{imp}; color: #e6f2ff; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
            elif 'COMM_Subtotal_숨김' in l: return f'background-color: #f2f2f2{imp}; color: #f2f2f2; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
            elif 'Unknown_Subtotal_숨김' in l: return f'background-color: #ffffe0{imp}; color: #ffffe0; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
            elif 'EX-RATE' in l: return f'background-color: #e2efda{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
            elif 'GRAND_TOTAL_MERGE' in l or any(k in l for k in ['TTL', 'Total', '소계']): return f'background-color: #ffffe0{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
            return ''
        for i in range(styler.index.nlevels): styler.map_index(highlight_total_index, axis=0, level=i)
        
    if apply_hkmc_color:
        def color_index_cells(v):
            val_str = str(v)
            if val_str in ['HYU', 'HKMC']: return f'background-color: #e6f2ff{imp};'
            if val_str == 'KIA': return f'background-color: #ffe6e6{imp};'
            if val_str == 'GM': return f'background-color: #e6e6e6{imp};'
            return ''
        if hasattr(styler, 'map_index'): styler.map_index(color_index_cells, axis=0, level=0)
        elif hasattr(styler, 'applymap_index'): styler.applymap_index(color_index_cells, axis=0, level=0)
        
    return styler
 
def optimize_html_headers(html_str, df):
    try:
        thead_start, thead_end = html_str.find('<thead>'), html_str.find('</thead>')
        if thead_start == -1 or thead_end == -1: return html_str
        thead_html = html_str[thead_start:thead_end+8]
        tr_matches = list(re.finditer(r'<tr[^>]*>(.*?)</tr>', thead_html, re.IGNORECASE | re.DOTALL))
        if len(tr_matches) < 2: return html_str
        
        row0_inner, row1_inner = tr_matches[0].group(1), tr_matches[1].group(1)
        ths0 = re.findall(r'<th[^>]*>.*?</th>', row0_inner, re.IGNORECASE | re.DOTALL)
        ths1 = re.findall(r'<th[^>]*>.*?</th>', row1_inner, re.IGNORECASE | re.DOTALL)
        
        index_names = list(df.index.names)
        for i in range(df.index.nlevels):
            if i < len(ths0) and i < len(ths1):
                name = str(index_names[i]) if index_names[i] is not None else ""
                width_style = "width: 50px !important; min-width: 50px !important; max-width: 50px !important; padding-left: 2px !important; padding-right: 2px !important; white-space: normal !important;" if name in ['Con.', 'SOP'] else "min-width: 80px;"
                ths0[i] = f'<th rowspan="2" style="vertical-align: middle !important; text-align: center !important; background-color: #002060 !important; color: white !important; border: 1px solid #8ea9db !important; {width_style}">{name}</th>'
                ths1[i] = ''
        new_thead = f"<thead>\n<tr>{''.join(ths0)}</tr>\n<tr>{''.join(ths1)}</tr>\n</thead>"
        modified_html = html_str[:thead_start] + new_thead + html_str[thead_end+8:]
        
        modified_html = re.sub(r'(<th[^>]*>)\s*ACT\s*(</th>)', r'\1<span class="act-hdr" style="color: #FFFF00 !important;">ACT</span>\2', modified_html, flags=re.IGNORECASE)
        return modified_html
    except Exception: return html_str
 
def post_process_html_styles(html_str):
    if '<tbody>' not in html_str: return html_str
    def process_row(match):
        row = match.group(0)
        if 'HYU_소계' in row: row = re.sub(r'^<tr', r'<tr class="total-row-hyu"', row.replace('HYU_소계', ''))
        elif 'KIA_소계' in row: row = re.sub(r'^<tr', r'<tr class="total-row-kia"', row.replace('KIA_소계', ''))
        elif 'GM_소계' in row: row = re.sub(r'^<tr', r'<tr class="total-row-gm"', row.replace('GM_소계', ''))
        elif 'DIRECT_Subtotal_숨김' in row: row = re.sub(r'^<tr', r'<tr class="total-row-direct"', row.replace('DIRECT_Subtotal_숨김', '')) 
        elif 'COMM_Subtotal_숨김' in row: row = re.sub(r'^<tr', r'<tr class="total-row-comm"', row.replace('COMM_Subtotal_숨김', '')) 
        elif 'Unknown_Subtotal_숨김' in row: row = re.sub(r'^<tr', r'<tr class="total-row"', row.replace('Unknown_Subtotal_숨김', '')) 
        elif 'EX-RATE' in row: row = re.sub(r'^<tr', r'<tr class="total-row-exrate"', row)
        elif 'GRAND_TOTAL_MERGE_START' in row:
            row = re.sub(r'^<tr', r'<tr class="total-row"', row)
            label_match = re.search(r'GRAND_TOTAL_MERGE_START(.*?)</th', row)
            if label_match:
                row = re.sub(r'<th[^>]*>GRAND_TOTAL_MERGE_START.*?</th>\s*<th[^>]*>GRAND_TOTAL_MERGE_DEL</th>\s*<th[^>]*>GRAND_TOTAL_MERGE_DEL</th>\s*<th[^>]*>GRAND_TOTAL_MERGE_DEL</th>',
                             f'<th colspan="4" style="text-align: left !important; padding-left: 15px !important; background-color: #ffffe0 !important; color: #002060 !important; font-weight: bold !important; border-top: 2px solid #8ea9db !important; border-bottom: 2px solid #8ea9db !important;">{label_match.group(1).strip()}</th>', row, flags=re.DOTALL)
        elif any(k in row for k in ['TTL', 'Total', '소계']): row = re.sub(r'^<tr', r'<tr class="total-row"', row)
        return row
    parts = html_str.split('<tbody>', 1)
    return parts[0] + '<tbody>' + re.sub(r'<tr[^>]*>.*?</tr>', process_row, parts[1], flags=re.DOTALL)
 
 
@st.cache_data
def load_and_preprocess(file):
    name = getattr(file, 'name', '').lower()
    xl = pd.ExcelFile(file, engine='pyxlsb') if name.endswith('.xlsb') else pd.ExcelFile(file)
    sheets = xl.sheet_names
    df = pd.read_excel(xl, sheet_name=sheets[0], header=4).iloc[:, :26]
    if df.shape[1] < 26:
        st.error(f"첫 번째 시트 '{sheets[0]}'의 5행 머리글 아래 열이 {df.shape[1]}개뿐입니다. 26개 열(Year \\~ Con.)이 필요합니다. "
                 f"전체 시트: {', '.join(map(str, sheets))}. 데이터 시트가 맨 앞에 있는지, 머리글이 5행에 있는지 확인해 주세요.")
        st.write("읽힌 머리글:", [str(c) for c in df.columns])
        st.stop()
    df.columns = ['Year', 'Month', 'Desc.', 'Date', 'STP', 'Customer', 'LK No.', "Q'ty",
                  'Rev. ($)', 'Rev. (€)', 'Rev. ₩', 'BIZ Type', 'Group 1', 'Group 2',
                  'Project', 'PF', 'Item', 'Source', 'KOx', 'Memo', 'CPS',
                  'EUR:USD', 'EUR:KRW', 'Business Type', 'Curr.', 'Con.']
 
    if 'BIZ Type' in df.columns:
        df['BIZ Type'] = df['BIZ Type'].replace(['COMM', 'comm', 'COMMERCIAL', 'commercial'], 'COMM').fillna('Unknown')
 
    df['Project'] = df['Project'].fillna('Unknown').astype(str).str.strip().replace({'nan': 'Unknown', 'None': 'Unknown', '': 'Unknown'})
    df['Con.'] = df['Con.'].fillna('').astype(str).str.strip().replace({'nan': '', 'None': ''})
    df['Group 1'] = df['Group 1'].fillna('').astype(str).str.strip().replace({'nan': '', 'None': ''})
    df['Group 2'] = df['Group 2'].fillna('').astype(str).str.strip().replace({'nan': '', 'None': ''})
    df['KOx'] = df['KOx'].fillna('').astype(str).str.strip().replace({'nan': '', 'None': ''})
    # [추가] Desc. 공백 정규화 ('26 FC1 ' 같은 값이 비교에서 빠지지 않도록)
    df['Desc.'] = df['Desc.'].astype(str).str.strip().str.replace(r'\s+', ' ', regex=True)
 
    sop_dict = {}
    if len(sheets) > 1:
        df_sop = pd.read_excel(xl, sheet_name=sheets[1])
        for k, v in zip(df_sop.iloc[:, 0], df_sop.iloc[:, 3]):
            if pd.notna(k):
                sop_dict[str(k).strip()] = v
 
    raw_sop = df['Project'].map(sop_dict)
    formatted_sop = pd.to_datetime(raw_sop, errors='coerce').dt.strftime('%Y.%m')
    df['SOP'] = formatted_sop.fillna(raw_sop.fillna('').astype(str)).replace({'nan': '', 'NaT': '', 'None': ''}).str.strip()
 
    df['Year'] = pd.to_numeric(df['Year'], errors='coerce')
    df['Month'] = pd.to_numeric(df['Month'], errors='coerce')
    df = df.dropna(subset=['Year', 'Month'])
    for c in ['Rev. (€)', 'Rev. ($)', 'Rev. ₩', "Q'ty"]:
        df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0)
 
    df.loc[(df['Item'] == 'VCMS') & (df['Source'] == 'KEM-KR'), 'Business Type'] = 'Power electronics'
    df.loc[(df['Item'] == 'VCMS') & (df['Source'] == 'KOASIA'), 'Business Type'] = 'Core Business'
 
    df = df.replace([np.inf, -np.inf], 0)
    df['Year'] = df['Year'].astype(int)
    df['Month'] = df['Month'].astype(int)
    df['Date'] = df['Date'].astype(str).str.replace('00:00:00', '').str.strip()
    return df
 
# ==========================================
# 3. FC 비교 기준 (핵심 규칙)
#    - FC1 : 1~7월 운영 기준 → 1~7월 리포트는 FC1 대비만 비교
#    - FC3 : 8~12월 운영 기준 → 8~12월 리포트는 FC1, FC3 모두 비교
#    - 연도 접두어('26')는 선택 연도에서 자동 생성 (하드코딩 제거)
# ==========================================
FC3_START_MONTH = 8
 
_CUR_YY = None   # 현재 보고 연도(2자리). fc_short에서 전년도 FC를 구분하는 데 사용
 
def get_fc_cols(year, month):
    """표시할 FC 목록. 마지막 항목이 달성률(ACHI)·EX-RATE 기준 FC.
    - 1~7월(FC1 기간): 전년도 FC3, 당해 FC1   예) 2026년 5월 → ['25 FC3', '26 FC1']
    - 8~12월(FC3 기간): 당해 FC1, 당해 FC3      예) 2026년 9월 → ['26 FC1', '26 FC3']"""
    global _CUR_YY
    yy = str(int(year))[-2:]
    _CUR_YY = yy
    if month >= FC3_START_MONTH:
        return [f'{yy} FC1', f'{yy} FC3']
    py = str(int(year) - 1)[-2:]
    return [f'{py} FC3', f'{yy} FC1']
 
def fc_short(fc):
    """'26 FC3' -> 'FC3'. 전년도 FC는 연도를 붙여 구분: '25 FC3' -> '25 FC3'"""
    parts = str(fc).split()
    if len(parts) == 2 and _CUR_YY is not None and parts[0] != _CUR_YY: return str(fc)
    return parts[-1]
 
def achi_col(fc): return f'ACHI % ({fc_short(fc)})'     # 'ACHI % (FC3)'
def value_cols(fcs): return list(fcs) + ['ACT']
def achi_fcs(fcs): return list(fcs)[-1:]                # 달성률·EX-RATE 기준: 1~7월 FC1, 8~12월 FC3
def metric_cols(fcs): return list(fcs) + ['ACT'] + [achi_col(f) for f in achi_fcs(fcs)]
 
def safe_ratio(num, den):
    if isinstance(num, pd.Series) or isinstance(den, pd.Series):
        return pd.Series(num).div(pd.Series(den)).replace([np.inf, -np.inf], 0).fillna(0)
    return num / den if den != 0 else 0.0
 
def fill_achi(target, phases, fcs):
    """target(dict 또는 Series)에 (phase, 'ACHI % (FCx)') = ACT / FCx 를 채움 (기준 FC 1개만)"""
    for p in phases:
        act = target.get((p, 'ACT'), 0)
        for fc in achi_fcs(fcs):
            target[(p, achi_col(fc))] = safe_ratio(act, target.get((p, fc), 0))
    return target
 
def phase_labels(year, month):
    prev_year, prev_month = (year - 1, 12) if month == 1 else (year, month - 1)
    m_str, pm_str = MONTH_NAMES.get(month, f'{month}'), MONTH_NAMES.get(prev_month, f'{prev_month}')
    phases = [f'{m_str}. {year}', f'YTD {m_str}. {year}', f'{year} TTL']
    return prev_year, prev_month, f'{pm_str}. {prev_year}', phases
 
def ordered_cols(prev_label, phases, fcs):
    return [(prev_label, 'ACT')] + [(p, c) for p in phases for c in metric_cols(fcs)]
 
def current_nonzero_mask(df, phase, fcs):
    m = pd.Series(False, index=df.index)
    for c in value_cols(fcs):
        if (phase, c) in df.columns: m |= df[(phase, c)].abs() >= 0.01
    return m
 
def ex_rate_fc_for_month(year, m):
    """환산 기준 FC: 실적 월 기준으로 1~7월은 FC1 환율, 8~12월은 FC3 환율"""
    yy = str(int(year))[-2:]
    return f'{yy} FC3' if m >= FC3_START_MONTH else f'{yy} FC1'
 
def calc_ex_rate_act(df_target, target_year, target_month_list, fc_label=None):
    """ACT를 FC 환율로 환산한 금액 합계.
    [수정] 보고 월이 아니라 '각 실적 월'에 따라 환율 기준 FC를 정함 (1~7월 FC1, 8~12월 FC3)
           → 8~12월 보고서의 YTD·연간에서도 1~7월 실적은 FC1 환율로 환산.
    [수정] FC 환율을 KOx별 첫 행 하나가 아니라 해당 월의 FC 행에서 읽음.
           해당 월 FC 환율이 없으면 같은 FC의 직전 월(같은 FC 구간 안) 환율을 쓰고, 그것도 없으면 환산하지 않음(ACT 그대로).
    fc_label 인자는 이전 호출과의 호환용으로 남겨 두었으며 사용하지 않음."""
    total_val = 0.0
    for kox in df_target['KOx'].unique():
        if pd.isna(kox) or kox == '': continue
        kox_df = df_target[(df_target['KOx'] == kox) & (df_target['Year'] == target_year)]
        rate_col = 'EUR:KRW' if kox in ['KOKOR', 'KEM-KR'] else 'EUR:USD'
 
        def first_rate(d):
            r = pd.to_numeric(d[rate_col], errors='coerce').replace(0, np.nan).dropna()
            return r.iloc[0] if not r.empty else np.nan
 
        for m in target_month_list:
            m_act_df = kox_df[(kox_df['Desc.'] == 'ACT') & (kox_df['Month'] == m)]
            act_sum = m_act_df['Rev. (€)'].sum()
            if act_sum == 0: continue
            act_rate = first_rate(m_act_df)
 
            fc = ex_rate_fc_for_month(target_year, m)
            start = FC3_START_MONTH if m >= FC3_START_MONTH else 1
            fc_rate = np.nan
            for mm in range(m, start - 1, -1):          # 해당 월 → 같은 FC 구간의 직전 월 순으로 찾음
                fc_rate = first_rate(kox_df[(kox_df['Desc.'] == fc) & (kox_df['Month'] == mm)])
                if pd.notna(fc_rate): break
 
            if pd.notna(fc_rate) and pd.notna(act_rate) and act_rate != 0:
                total_val += act_sum * (fc_rate / act_rate)
            else:
                total_val += act_sum
    return total_val
 
def build_ex_rate_rows(df_target, year, month, phases, fcs, base_total, index_names, pad=' '):
    """'FCx EX-RATE' 행 생성 (1~7월 보고: FC1 EX-RATE / 8~12월 보고: FC3 EX-RATE, 1행).
    환율은 실적 월별로 1~7월 FC1, 8~12월 FC3 적용(calc_ex_rate_act). 달성률 분모는 행 이름의 FC 합계."""
    if MEASURE != '매출 (€)': return []   # 환율 환산은 € 매출 기준에서만 의미가 있음
    month_lists = {phases[0]: [month], phases[1]: list(range(1, month + 1)), phases[2]: list(range(1, 13))}
    index_names = list(index_names)
    rows = []
    for fc in achi_fcs(fcs):
        row = pd.Series(np.nan, index=base_total.index)
        for p in phases:
            act_val = calc_ex_rate_act(df_target, year, month_lists[p], fc)
            row[(p, 'ACT')] = act_val
            row[(p, achi_col(fc))] = safe_ratio(act_val, base_total.get((p, fc), 0))
        label = f'{fc_short(fc)} EX-RATE'
        if len(index_names) > 1:
            idx = pd.MultiIndex.from_tuples([tuple([label] + [pad] * (len(index_names) - 1))], names=index_names)
        else:
            idx = pd.Index([label], name=index_names[0])
        rows.append(pd.DataFrame([row], index=idx))
    return rows
 
# ==========================================
# 4. 리포트 생성 함수
# ==========================================
def build_summary_report(df_sub, index_cols, year, month, total_label="TTL (K.€)", index_names=None, sort_by_current_act=False, add_ex_rate=False):
    if df_sub.empty: return pd.DataFrame(), "", ""
    df_sub = df_sub.copy()
    for c in index_cols:
        df_sub[c] = df_sub[c].fillna('').astype(str).str.strip().replace({'nan': '', 'NaT': '', 'None': ''})
 
    fcs = get_fc_cols(year, month)
    prev_year, prev_month, col_prev, phases = phase_labels(year, month)
    phase_curr = phases[0]
 
    def get_pivot(d): return d.pivot_table(index=index_cols, columns='Desc.', values='Rev. (€)', aggfunc='sum').fillna(0) if not d.empty else pd.DataFrame()
    s_prev = df_sub[(df_sub['Year'] == prev_year) & (df_sub['Month'] == prev_month) & (df_sub['Desc.'] == 'ACT')].groupby(index_cols)['Rev. (€)'].sum()
    p_curr = get_pivot(df_sub[(df_sub['Year'] == year) & (df_sub['Month'] == month)])
    p_ytd = get_pivot(df_sub[(df_sub['Year'] == year) & (df_sub['Month'] <= month)])
    p_ttl = get_pivot(df_sub[(df_sub['Year'] == year)])
 
    all_indices = set()
    for p in [s_prev, p_curr, p_ytd, p_ttl]:
        if not p.empty:
            if isinstance(p.index, pd.MultiIndex):
                all_indices.update([clean_idx_tuple(x) for x in p.index.tolist()])
            else:
                all_indices.update([clean_idx_tuple((x,)) for x in p.index.tolist()])
    if not all_indices: return pd.DataFrame(), col_prev, phase_curr
 
    all_indices = sorted(list(all_indices), key=lambda x: tuple(str(i) for i in x))
    current_index_names = index_names if index_names else (['CPS'] if index_cols == ['CPS'] else index_cols)
    idx = pd.MultiIndex.from_tuples(all_indices, names=current_index_names) if len(index_cols) > 1 else pd.Index([x[0] for x in all_indices], name=current_index_names[0])
 
    combined_dict = {(col_prev, 'ACT'): s_prev.reindex(idx).fillna(0) if not s_prev.empty else pd.Series(0.0, index=idx)}
    for phase_name, data in zip(phases, [p_curr, p_ytd, p_ttl]):
        for c in value_cols(fcs):
            combined_dict[(phase_name, c)] = data[c].reindex(idx).fillna(0) if not data.empty and c in data.columns else pd.Series(0.0, index=idx)
    fill_achi(combined_dict, phases, fcs)
 
    cols = ordered_cols(col_prev, phases, fcs)
    final_df = pd.DataFrame({k: combined_dict[k] for k in cols})
    final_df.columns = pd.MultiIndex.from_tuples(cols)
    final_df.index.names = current_index_names
 
    val_cols = [c for c in final_df.columns if c[1] in value_cols(fcs)]
    final_df = final_df.loc[final_df[val_cols].abs().sum(axis=1) >= 0.01]
 
    if sort_by_current_act and (phase_curr, 'ACT') in final_df.columns: final_df = final_df.sort_values(by=(phase_curr, 'ACT'), ascending=False)
 
    if 'BIZ Type' in final_df.index.names:
        cats = pd.CategoricalDtype(categories=['DIRECT', 'COMM', 'Unknown'], ordered=True)
        try:
            final_df.index = final_df.index.set_levels(final_df.index.levels[0].astype(cats), level=0)
            final_df = final_df.sort_index(level=0)
        except: pass
 
    total_row = fill_achi(final_df.sum(numeric_only=True), phases, fcs)
    if isinstance(final_df.index, pd.MultiIndex):
        total_idx = tuple([total_label] + [''] * (len(final_df.index.names)-1))
        t_df = pd.DataFrame([total_row], index=pd.MultiIndex.from_tuples([total_idx], names=final_df.index.names))
    else:
        t_df = pd.DataFrame([total_row], index=pd.Index([total_label], name=final_df.index.name))
 
    dfs_to_concat = [final_df, t_df]
    if add_ex_rate:
        dfs_to_concat += build_ex_rate_rows(df_sub, year, month, phases, fcs, total_row, final_df.index.names, pad='')
    return pd.concat(dfs_to_concat), col_prev, phase_curr
 
def get_biz_type_detailed_report(df, year, month):
    df = df.copy()
    for c in ['BIZ Type', 'KOx']:
        df[c] = df[c].fillna('').astype(str).str.strip().replace({'nan': '', 'NaT': '', 'None': ''})
 
    fcs = get_fc_cols(year, month)
    prev_year, prev_month, prev_phase_name, phase_names = phase_labels(year, month)
    cols = ordered_cols(prev_phase_name, phase_names, fcs)
 
    results = []
    biz_categories = ['DIRECT', 'COMM', 'Unknown']
    for biz in biz_categories:
        biz_df = df[(df['BIZ Type'] == biz) & (df['Year'] == year)]
        p_prev_df = df[(df['BIZ Type'] == biz) & (df['Year'] == prev_year) & (df['Month'] == prev_month)]
        if biz_df.empty and p_prev_df.empty: continue
 
        def piv(d): return d.pivot_table(index=['BIZ Type', 'KOx'], columns='Desc.', values='Rev. (€)', aggfunc='sum').fillna(0) if not d.empty else pd.DataFrame()
        p_m, p_y, p_fy, p_prev = piv(biz_df[biz_df['Month'] == month]), piv(biz_df[biz_df['Month'] <= month]), piv(biz_df), piv(p_prev_df)
 
        all_idx = set()
        for p in [p_m, p_y, p_fy, p_prev]:
            if not p.empty:
                p.index = pd.MultiIndex.from_tuples([clean_idx_tuple(x) for x in p.index.tolist()], names=['BIZ Type', 'KOx'])
                all_idx.update(p.index.tolist())
        if not all_idx: continue
 
        idx = pd.MultiIndex.from_tuples(sorted(list(all_idx), key=lambda x: tuple(str(i) for i in x)), names=['BIZ Type', 'KOx'])
        p_m, p_y, p_fy, p_prev = [p.reindex(idx, fill_value=0) for p in (p_m, p_y, p_fy, p_prev)]
 
        combined_dict = {(prev_phase_name, 'ACT'): p_prev.get('ACT', pd.Series(0.0, index=idx))}
        for phase_name, data in [(phase_names[0], p_m), (phase_names[1], p_y), (phase_names[2], p_fy)]:
            for c in value_cols(fcs):
                combined_dict[(phase_name, c)] = data.get(c, pd.Series(0.0, index=idx))
        fill_achi(combined_dict, phase_names, fcs)
 
        combined = pd.DataFrame({k: combined_dict[k] for k in cols}, index=idx)
        combined = combined[current_nonzero_mask(combined, phase_names[0], fcs)]
        if combined.empty: continue
        combined = combined.sort_values(by=(phase_names[0], 'ACT'), ascending=False)
 
        subtotal = fill_achi(combined.sum(numeric_only=True), phase_names, fcs)
        results.append(combined)
        results.append(pd.DataFrame([subtotal], index=pd.MultiIndex.from_tuples([(biz, f'{biz}_Subtotal_숨김')], names=['BIZ Type', 'KOx'])))
 
    if not results: return pd.DataFrame(), phase_names[0]
 
    final_df = pd.concat(results)
    grand_total = final_df[~final_df.index.get_level_values(1).str.contains('Subtotal_숨김', na=False)].sum(numeric_only=True)
    fill_achi(grand_total, phase_names, fcs)
    grand_row = pd.DataFrame([grand_total], index=pd.MultiIndex.from_tuples([('TTL (K.€)', ' ')], names=['BIZ Type', 'KOx']))
 
    valid_biz_df = df[df['BIZ Type'].isin(biz_categories)]
    ex_rows = build_ex_rate_rows(valid_biz_df, year, month, phase_names, fcs, grand_total, ['BIZ Type', 'KOx'])
    return pd.concat([final_df, grand_row] + ex_rows), phase_names[0]
 
def get_core_biz_summary_report(df, year, month):
    fcs = get_fc_cols(year, month)
    prev_year, prev_month, prev_phase_name, phase_names = phase_labels(year, month)
    cols = ordered_cols(prev_phase_name, phase_names, fcs)
 
    df_core = df[df['Business Type'].str.contains("Core", case=False, na=False)].copy()
    if df_core.empty: return pd.DataFrame(), phase_names[0]
 
    df_core['Cust. GR'] = df_core['Group 1'].replace({'HYU': 'HKMC', 'KIA': 'HKMC', 'GM': 'GM'})
    for c in ['Cust. GR', 'KOx']:
        df_core[c] = df_core[c].fillna('').astype(str).str.strip().replace({'nan': '', 'NaT': '', 'None': ''})
 
    results = []
    unique_grs = [g for g in ['HKMC', 'GM'] if g in df_core['Cust. GR'].values]
    unique_grs += [g for g in df_core['Cust. GR'].dropna().unique() if g not in ['HKMC', 'GM'] and g != '']
 
    for gr in unique_grs:
        gr_df = df_core[df_core['Cust. GR'] == gr]
        def piv(d): return d.pivot_table(index=['Cust. GR', 'KOx'], columns='Desc.', values='Rev. (€)', aggfunc='sum').fillna(0)
        p_m = piv(gr_df[(gr_df['Year'] == year) & (gr_df['Month'] == month)])
        p_y = piv(gr_df[(gr_df['Year'] == year) & (gr_df['Month'] <= month)])
        p_fy = piv(gr_df[gr_df['Year'] == year])
        p_prev = piv(gr_df[(gr_df['Year'] == prev_year) & (gr_df['Month'] == prev_month)])
 
        all_idx = set()
        for p in [p_m, p_y, p_fy, p_prev]:
            if not p.empty:
                p.index = pd.MultiIndex.from_tuples([clean_idx_tuple(x) for x in p.index.tolist()], names=['Cust. GR', 'KOx'])
                all_idx.update(p.index.tolist())
        if not all_idx: continue
 
        order_map = {'KOASIA': 1, 'KOKOR': 2, 'KOIN': 3, 'KOA': 4}
        idx_list = sorted(list(all_idx), key=lambda x: (order_map.get(str(x[1]), 99), str(x[1])))
        idx = pd.MultiIndex.from_tuples(idx_list, names=['Cust. GR', 'KOx'])
 
        combined_dict = {(prev_phase_name, 'ACT'): p_prev.reindex(idx, fill_value=0).get('ACT', pd.Series(0.0, index=idx))}
        for phase_name, data in [(phase_names[0], p_m), (phase_names[1], p_y), (phase_names[2], p_fy)]:
            data = data.reindex(idx, fill_value=0)
            for c in value_cols(fcs): combined_dict[(phase_name, c)] = data.get(c, pd.Series(0.0, index=idx))
        fill_achi(combined_dict, phase_names, fcs)
 
        combined = pd.DataFrame({k: combined_dict[k] for k in cols}, index=idx)
        combined = combined[current_nonzero_mask(combined, phase_names[0], fcs)]
        if combined.empty: continue
 
        subtotal = fill_achi(combined.sum(numeric_only=True), phase_names, fcs)
        results.append(combined)
        subtotal_idx_name = 'HYU_소계' if gr == 'HKMC' else 'GM_소계'
        results.append(pd.DataFrame([subtotal], index=pd.MultiIndex.from_tuples([('', subtotal_idx_name)], names=['Cust. GR', 'KOx'])))
 
    if not results: return pd.DataFrame(), phase_names[0]
 
    final_df = pd.concat(results)
    grand_total = final_df[final_df.index.get_level_values(1).str.contains('소계', na=False)].sum(numeric_only=True)
    fill_achi(grand_total, phase_names, fcs)
    grand_row = pd.DataFrame([grand_total], index=pd.MultiIndex.from_tuples([('Core Biz Rev. TTL (K.€)', ' ')], names=['Cust. GR', 'KOx']))
 
    ex_rows = build_ex_rate_rows(df_core, year, month, phase_names, fcs, grand_total, ['Cust. GR', 'KOx'])
    return pd.concat([final_df, grand_row] + ex_rows), phase_names[0]
 
def get_biz_report(df, biz_type, year, month):
    df = df.copy()
    for c in ['Project', 'Con.', 'SOP', 'Group 1', 'Group 2']:
        if c in df.columns:
            df[c] = df[c].fillna('').astype(str).str.strip().replace({'nan': '', 'NaT': '', 'None': ''})
    df['Project'] = df['Project'].replace({'': 'Unknown'})
 
    fcs = get_fc_cols(year, month)
    prev_year, prev_month, prev_phase_name, phase_names = phase_labels(year, month)
    cols = ordered_cols(prev_phase_name, phase_names, fcs)
    idx_names = ['Cust. GR', 'Project', 'Con.', 'SOP']
 
    biz_mask = df['Business Type'].str.contains(biz_type, case=False, na=False)
    df_biz = df[biz_mask & (df['Year'] == year)].copy()
    brands = ['HYU', 'KIA'] if biz_type == 'Power' else ['HYU', 'KIA', 'GM']
 
    results = []
    for brand in brands:
        if brand == 'GM':
            gm_mask = lambda d: (d['Project'] == 'GM') | (d['Group 1'] == 'GM') | (d['Group 2'] == 'GM')
            brand_df = df_biz[gm_mask(df_biz)]
            prev_mask = biz_mask & (df['Year'] == prev_year) & (df['Month'] == prev_month) & gm_mask(df)
            sd = {(prev_phase_name, 'ACT'): df[prev_mask & (df['Desc.'] == 'ACT')]['Rev. (€)'].sum()}
            for p_name, d in [(phase_names[0], brand_df[brand_df['Month'] == month]),
                              (phase_names[1], brand_df[brand_df['Month'] <= month]),
                              (phase_names[2], brand_df)]:
                for c in value_cols(fcs): sd[(p_name, c)] = d[d['Desc.'] == c]['Rev. (€)'].sum()
            fill_achi(sd, phase_names, fcs)
            subtotal = pd.Series({k: sd[k] for k in cols})
            results.append(pd.DataFrame([subtotal], index=pd.MultiIndex.from_tuples([(brand, f'{brand}_소계', '', '')], names=idx_names)))
            continue
 
        brand_df = df_biz[df_biz['Group 2'] == brand].copy()
        prev_mask = biz_mask & (df['Year'] == prev_year) & (df['Month'] == prev_month) & (df['Group 2'] == brand)
        df_prev_brand = df[prev_mask].copy()
        if brand_df.empty and df_prev_brand.empty: continue
 
        def piv(d): return d.pivot_table(index=['Project', 'Con.', 'SOP'], columns='Desc.', values='Rev. (€)', aggfunc='sum').fillna(0) if not d.empty else pd.DataFrame()
        p_m, p_y, p_fy, p_prev = piv(brand_df[brand_df['Month'] == month]), piv(brand_df[brand_df['Month'] <= month]), piv(brand_df), piv(df_prev_brand)
 
        all_idx = set()
        for p in [p_prev, p_m, p_y, p_fy]:
            if not p.empty:
                p.index = pd.MultiIndex.from_tuples([clean_idx_tuple(x) for x in p.index.tolist()], names=['Project', 'Con.', 'SOP'])
                all_idx.update(p.index.tolist())
        if not all_idx: continue
 
        idx = pd.MultiIndex.from_tuples(sorted(list(all_idx), key=lambda x: tuple(str(i) for i in x)), names=['Project', 'Con.', 'SOP'])
        p_prev, p_m, p_y, p_fy = [p.reindex(idx, fill_value=0) for p in (p_prev, p_m, p_y, p_fy)]
 
        combined_dict = {(prev_phase_name, 'ACT'): p_prev['ACT'] if 'ACT' in p_prev.columns else pd.Series(0.0, index=idx)}
        for phase_name, data in [(phase_names[0], p_m), (phase_names[1], p_y), (phase_names[2], p_fy)]:
            for c in value_cols(fcs):
                combined_dict[(phase_name, c)] = data[c] if c in data.columns else pd.Series(0.0, index=idx)
        fill_achi(combined_dict, phase_names, fcs)
        combined = pd.DataFrame({k: combined_dict[k] for k in cols}, index=idx)
 
        # Core Biz HYU/KIA: 당월 ACT가 OTHERS_THRESHOLD 미만인 항목은 Others로 합산
        if "Core" in biz_type and brand in ['HYU', 'KIA']:
            curr_act = combined[(phase_names[0], 'ACT')]
            is_explicit_others = pd.Series([str(x[0]).strip().lower() == 'others' for x in combined.index], index=combined.index)
            top_mask = (curr_act >= OTHERS_THRESHOLD) & (~is_explicit_others)
            main_df = combined[top_mask].copy()
            oth_source_df = combined[~top_mask].copy()
            if not main_df.empty:
                main_df = main_df.sort_values(by=(phase_names[0], 'ACT'), ascending=False)
            combined = main_df
            if not oth_source_df.empty:
                oth_sum = fill_achi(oth_source_df.sum(numeric_only=True), phase_names, fcs)
                val_cols = [c for c in combined.columns if c[1] in value_cols(fcs)]
                if oth_sum[val_cols].abs().sum() >= 0.01:
                    oth_row = pd.DataFrame([oth_sum], index=pd.MultiIndex.from_tuples([('Others', '', '')], names=['Project', 'Con.', 'SOP']))
                    combined = pd.concat([main_df, oth_row])
        else:
            combined = combined[current_nonzero_mask(combined, phase_names[0], fcs)]
            if not combined.empty:
                combined = combined.sort_values(by=(phase_names[0], 'ACT'), ascending=False)
 
        if combined.empty: continue
 
        subtotal = fill_achi(combined.sum(numeric_only=True), phase_names, fcs)
        combined.index = pd.MultiIndex.from_tuples([(brand, p, c, s) for p, c, s in combined.index], names=idx_names)
        results.append(combined)
        results.append(pd.DataFrame([subtotal], index=pd.MultiIndex.from_tuples([(brand, f'{brand}_소계', '', '')], names=idx_names)))
 
    if not results: return pd.DataFrame(), phase_names
    final_df = pd.concat(results)
 
    grand_total = final_df[final_df.index.get_level_values(1).str.contains('소계', na=False)].sum(numeric_only=True)
    fill_achi(grand_total, phase_names, fcs)
    grand_label = f'{BIZ_CONFIG.get(biz_type, biz_type)} Rev. TTL (K.€)'
    grand_row = pd.DataFrame([grand_total], index=pd.MultiIndex.from_tuples([(f'GRAND_TOTAL_MERGE_START{grand_label}', 'GRAND_TOTAL_MERGE_DEL', 'GRAND_TOTAL_MERGE_DEL', 'GRAND_TOTAL_MERGE_DEL')], names=idx_names))
    return pd.concat([final_df, grand_row]), phase_names
 
def get_others_detail_report(df, biz_type, year, month):
    """[추가] Sales Revenue 표에서 HYU/KIA별 'Others'로 합쳐져 보이지 않던 프로젝트 상세.
    get_biz_report와 같은 기준(당월 ACT < OTHERS_THRESHOLD, 또는 프로젝트명이 'Others')으로 골라
    같은 열 구성(전월 ACT / 당월 / YTD / 연간)으로 보여 줌. 브랜드 소계 = 본 표의 Others 행."""
    df = df.copy()
    for c in ['Project', 'Con.', 'SOP', 'Group 1', 'Group 2']:
        if c in df.columns:
            df[c] = df[c].fillna('').astype(str).str.strip().replace({'nan': '', 'NaT': '', 'None': ''})
    df['Project'] = df['Project'].replace({'': 'Unknown'})
 
    fcs = get_fc_cols(year, month)
    prev_year, prev_month, prev_phase_name, phase_names = phase_labels(year, month)
    cols = ordered_cols(prev_phase_name, phase_names, fcs)
    idx_names = ['Cust. GR', 'Project', 'Con.', 'SOP']
    biz_mask = df['Business Type'].str.contains(biz_type, case=False, na=False)
    df_biz = df[biz_mask & (df['Year'] == year)].copy()
 
    results = []
    for brand in ['HYU', 'KIA']:
        brand_df = df_biz[df_biz['Group 2'] == brand].copy()
        df_prev_brand = df[biz_mask & (df['Year'] == prev_year) & (df['Month'] == prev_month) & (df['Group 2'] == brand)].copy()
        if brand_df.empty and df_prev_brand.empty: continue
 
        def piv(d): return d.pivot_table(index=['Project', 'Con.', 'SOP'], columns='Desc.', values='Rev. (€)', aggfunc='sum').fillna(0) if not d.empty else pd.DataFrame()
        p_m, p_y, p_fy, p_prev = piv(brand_df[brand_df['Month'] == month]), piv(brand_df[brand_df['Month'] <= month]), piv(brand_df), piv(df_prev_brand)
        all_idx = set()
        for p in [p_prev, p_m, p_y, p_fy]:
            if not p.empty:
                p.index = pd.MultiIndex.from_tuples([clean_idx_tuple(x) for x in p.index.tolist()], names=['Project', 'Con.', 'SOP'])
                all_idx.update(p.index.tolist())
        if not all_idx: continue
        idx = pd.MultiIndex.from_tuples(sorted(list(all_idx), key=lambda x: tuple(str(i) for i in x)), names=['Project', 'Con.', 'SOP'])
        p_prev, p_m, p_y, p_fy = [p.reindex(idx, fill_value=0) for p in (p_prev, p_m, p_y, p_fy)]
 
        combined_dict = {(prev_phase_name, 'ACT'): p_prev['ACT'] if 'ACT' in p_prev.columns else pd.Series(0.0, index=idx)}
        for phase_name, data in [(phase_names[0], p_m), (phase_names[1], p_y), (phase_names[2], p_fy)]:
            for c in value_cols(fcs):
                combined_dict[(phase_name, c)] = data[c] if c in data.columns else pd.Series(0.0, index=idx)
        fill_achi(combined_dict, phase_names, fcs)
        combined = pd.DataFrame({k: combined_dict[k] for k in cols}, index=idx)
 
        is_explicit_others = pd.Series([str(x[0]).strip().lower() == 'others' for x in combined.index], index=combined.index)
        if "Core" in biz_type:
            oth_mask = (combined[(phase_names[0], 'ACT')] < OTHERS_THRESHOLD) | is_explicit_others   # get_biz_report와 동일 기준
        else:
            oth_mask = is_explicit_others   # PE 표는 금액 기준 합산을 하지 않음 → 데이터상 'Others' 프로젝트만 해당
        oth = combined[oth_mask]
        val_cols = [c for c in oth.columns if c[1] in value_cols(fcs)]
        oth = oth[oth[val_cols].abs().sum(axis=1) >= 0.01]
        if oth.empty: continue
        oth = oth.sort_values(by=[(phase_names[0], 'ACT'), (phase_names[1], 'ACT')], ascending=False)
 
        subtotal = fill_achi(oth.sum(numeric_only=True), phase_names, fcs)
        oth.index = pd.MultiIndex.from_tuples([(brand, p, c, s) for p, c, s in oth.index], names=idx_names)
        results.append(oth)
        results.append(pd.DataFrame([subtotal], index=pd.MultiIndex.from_tuples([(brand, f'{brand}_소계', '', '')], names=idx_names)))
 
    if not results: return pd.DataFrame(), phase_names
    final_df = pd.concat(results)
    grand_total = final_df[final_df.index.get_level_values(1).str.contains('소계', na=False)].sum(numeric_only=True)
    fill_achi(grand_total, phase_names, fcs)
    grand_label = f'{BIZ_CONFIG.get(biz_type, biz_type)} Others TTL (K.€)'
    grand_row = pd.DataFrame([grand_total], index=pd.MultiIndex.from_tuples([(f'GRAND_TOTAL_MERGE_START{grand_label}', 'GRAND_TOTAL_MERGE_DEL', 'GRAND_TOTAL_MERGE_DEL', 'GRAND_TOTAL_MERGE_DEL')], names=idx_names))
    return pd.concat([final_df, grand_row]), phase_names
 
TREND_GROUP_COL = 'Group 2'   # Sales Revenue Trend 집계 기준 (기존 CPS → Group 2)
 
def build_trend_report(df, end_year, end_month, group_col=TREND_GROUP_COL):
    months, curr_y, curr_m = [], end_year, end_month
    for _ in range(12):
        months.append((curr_y, curr_m))
        curr_m -= 1
        if curr_m == 0: curr_m, curr_y = 12, curr_y - 1
    months.reverse()
 
    df_act = df[df['Desc.'] == 'ACT'].copy()
    df_act[group_col] = df_act[group_col].fillna('').astype(str).str.strip().replace({'': '(미지정)', 'nan': '(미지정)', 'None': '(미지정)'})
    grp_list = sorted(df_act[group_col].unique().tolist())
 
    pivot_data = {}
    for y, m in months:
        col_name = f"{MONTH_NAMES[m]}.{str(y)[-2:]}"
        temp_df = df_act[(df_act['Year'] == y) & (df_act['Month'] == m)]
        pivot_data[col_name] = temp_df.groupby(group_col)['Rev. (€)'].sum()
 
    trend_df = pd.DataFrame(pivot_data).reindex(grp_list).fillna(0)
    trend_df = trend_df.loc[(trend_df.sum(axis=1) != 0)]
    trend_df.loc['TTL (K.€)'] = trend_df.sum(numeric_only=True)
    trend_df.columns.name = None
    trend_df.index.name = group_col
    trend_df.columns = [col.strip() for col in trend_df.columns.values]
    return trend_df
 
def render_html_view(df, phase_curr, apply_color=False, is_biz=False):
    table_id = f"table_{uuid.uuid4().hex[:8]}"
    df_display = df.replace(0, '')
    format_dict = {col: (format_percentage_html_no_trend if 'TTL' in str(col[0]) else format_percentage_html) if 'ACHI' in str(col[1]) else format_k_val for col in df.columns}
    table_class = 'class="report-table biz-table"' if is_biz else 'class="report-table"'
    styler = df_display.style.format(format_dict, na_rep='').set_table_attributes(table_class)
    if not is_biz: styler.set_table_styles([{'selector': 'th, td', 'props': [('border-collapse', 'separate')]}, {'selector': 'tr', 'props': [('display', 'table-row')]}])
    styler.set_properties(subset=get_numeric_cols(df), **{'text-align': 'right'})
    styler = apply_common_styles(styler, apply_hkmc_color=apply_color)
    html_str = post_process_html_styles(optimize_html_headers(styler.to_html(), df))
    return U(f'{get_dynamic_highlight_css(table_id, df, phase_curr)}<div id="{table_id}" class="table-container">{html_str}</div>')
 
def render_biz_html_table(df, phase_curr, apply_color=False):
    return render_html_view(df, phase_curr, apply_color=apply_color, is_biz=True)
 
def render_trend_html_table(df, apply_color=False):
    table_id = f"table_{uuid.uuid4().hex[:8]}"
    # 인덱스 이름(Group 2)을 월 머리글과 같은 줄에 두어 머리글이 두 줄로 끊겨 보이지 않게 함
    df = df.copy()
    grp_label = df.index.name
    df.index.name = None
    df.columns.name = grp_label
    styler = df.replace(0, '').style.format({col: format_k_val for col in df.columns}, na_rep='').set_table_attributes('class="report-table trend-table"')
    styler.set_properties(**{'text-align': 'right'})
    html_str = post_process_html_styles(apply_common_styles(styler, apply_hkmc_color=apply_color).to_html())
    return U(f'{get_trend_highlight_css(table_id)}<div id="{table_id}" class="table-container">{html_str}</div>')
 
def build_fc_vs_act_chart(raw_df, year, month):
    """당월 CPS별 FC vs ACT 차트. 1~7월: FC1 vs ACT / 8~12월: FC1·FC3 vs ACT"""
    fcs = get_fc_cols(year, month)
    df_c = raw_df[(raw_df['Year'] == year) & (raw_df['Month'] == month) & (raw_df['Desc.'].isin(value_cols(fcs)))]
    if df_c.empty: return None
 
    cps_pivot = df_c.pivot_table(index='CPS', columns='Desc.', values='Rev. (€)', aggfunc='sum').fillna(0).reset_index()
    proj_pivot = df_c.pivot_table(index=['CPS', 'Project'], columns='Desc.', values='Rev. (€)', aggfunc='sum').fillna(0).reset_index()
    for c in value_cols(fcs):
        if c not in cps_pivot.columns: cps_pivot[c] = 0.0
        if c not in proj_pivot.columns: proj_pivot[c] = 0.0
 
    def diff_html(act_k, fc_k, name):
        diff = act_k - fc_k
        pct = f"{diff / fc_k * 100:+.1f}%" if fc_k != 0 else ("+100.0%" if act_k > 0 else "N/A")
        color = 'darkred' if diff < 0 else 'darkblue'
        return f"<span style='color: {color};'>vs {name} {diff:+,.0f} K.€ ({pct})</span>"
 
    hover = {c: [] for c in value_cols(fcs)}
    for cps in cps_pivot['CPS']:
        cps_data = proj_pivot[proj_pivot['CPS'] == cps]
        for fc in fcs:
            top = cps_data.sort_values(by=fc, ascending=False).head(5)
            if top[fc].sum() != 0:
                lines = [f"<br><b>[Top 5 Projects ({fc_short(fc)} Target)]</b>"]
                lines += [f"{i}. {r['Project']} : {r[fc] / SCALE:,.0f} K.€" for i, (_, r) in enumerate(top.iterrows(), 1)]
                hover[fc].append("<br>".join(lines))
            else:
                hover[fc].append(f"<br><b>[No {fc_short(fc)} Data]</b>")
        top = cps_data.sort_values(by='ACT', ascending=False).head(5)
        if top['ACT'].sum() != 0:
            lines = ["<br><b>[Top 5 Projects (ACT Actual)]</b>"]
            for i, (_, r) in enumerate(top.iterrows(), 1):
                act_k = r['ACT'] / SCALE
                diffs = " | ".join(diff_html(act_k, r[fc] / SCALE, fc_short(fc)) for fc in fcs)
                lines.append(f"{i}. {r['Project']} : {act_k:,.0f} K.€ | {diffs}")
            hover['ACT'].append("<br>".join(lines))
        else:
            hover['ACT'].append("<br><b>[No ACT Data]</b>")
 
    colors = {fcs[0]: '#c7c7c7', 'ACT': '#1f77b4'}
    if len(fcs) > 1: colors[fcs[1]] = '#8ea9db'
    bars = []
    for c in value_cols(fcs):
        name = fc_short(c) if c != 'ACT' else 'ACT'
        y = cps_pivot[c] / SCALE
        bars.append(go.Bar(name=name, x=cps_pivot['CPS'], y=y, marker_color=colors[c],
                           text=y.apply(lambda x: f'{x:,.0f}'), textposition='inside',
                           textfont=dict(color='white', size=12, weight='bold'),
                           customdata=hover[c],
                           hovertemplate=f"<b>CPS: %{{x}}</b><br>{name}: %{{y:,.0f}} K.€%{{customdata}}<extra></extra>"))
    fig = go.Figure(data=bars)
    title_fc = ' & '.join(fc_short(f) for f in fcs)
    fig.update_layout(height=300, barmode='group', title=f'[{MONTH_NAMES.get(month)}] {title_fc} vs ACT by CPS (K.€)',
                      plot_bgcolor='rgba(0,0,0,0)', yaxis=dict(showgrid=True, gridcolor='#e6e6e6', visible=False),
                      margin=dict(l=20, r=20, t=50, b=20),
                      legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
    return unitize_fig(fig)
 
 
# ==========================================
# 5. 보고서 레이어: 요약 KPI / 자동 코멘트 / 엑셀·HTML 내보내기
# ==========================================
def build_kpi_summary(raw_df, year, month):
    """당월·YTD·연간의 ACT와 FC 대비 차이·달성률 (1~7월 FC1 / 8~12월 FC1·FC3)"""
    fcs = get_fc_cols(year, month)
    _, _, _, phases = phase_labels(year, month)
    d = raw_df[raw_df['Year'] == year]
    masks = {phases[0]: d['Month'] == month, phases[1]: d['Month'] <= month, phases[2]: d['Month'] > 0}
    rows = []
    for p, m in masks.items():
        sub = d[m]
        act = sub.loc[sub['Desc.'] == 'ACT', 'Rev. (€)'].sum()
        row = {'구간': p, 'ACT': act}
        for fc in fcs:
            v = sub.loc[sub['Desc.'] == fc, 'Rev. (€)'].sum()
            s = fc_short(fc)
            row[s] = v
            row[f'GAP vs {s}'] = act - v
            row[achi_col(fc)] = safe_ratio(act, v)
        rows.append(row)
    return pd.DataFrame(rows).set_index('구간')
 
def build_gap_table(raw_df, year, month, by, fc, ytd=False):
    d = raw_df[(raw_df['Year'] == year) & ((raw_df['Month'] <= month) if ytd else (raw_df['Month'] == month))]
    d = d[d['Desc.'].isin([fc, 'ACT'])]
    if d.empty: return pd.DataFrame(columns=[fc, 'ACT', 'GAP'])
    p = d.pivot_table(index=by, columns='Desc.', values='Rev. (€)', aggfunc='sum').fillna(0)
    for c in [fc, 'ACT']:
        if c not in p.columns: p[c] = 0.0
    p['GAP'] = p['ACT'] - p[fc]
    p = p[(p[fc].abs() + p['ACT'].abs()) > 0]
    return p.sort_values('GAP')
 
def _fmt_k(v): return f"{v / SCALE:+,.0f}K€"
 
def build_commentary(raw_df, year, month, top_n=3):
    """보고용 자동 코멘트. 각 비교 FC마다 전체 → CPS → 프로젝트 순으로 차이를 요약"""
    fcs = get_fc_cols(year, month)
    _, _, _, phases = phase_labels(year, month)
    kpi = build_kpi_summary(raw_df, year, month)
    lines = []
    for label, p in [('당월', phases[0]), ('YTD', phases[1])]:
        act = kpi.loc[p, 'ACT']
        parts = [f"{label} 매출 {act / SCALE:,.0f}K€"]
        for fc in fcs:
            s = fc_short(fc)
            parts.append(f"{s} 대비 {_fmt_k(kpi.loc[p, f'GAP vs {s}'])} (달성률 {kpi.loc[p, achi_col(fc)]:.0%})")
        lines.append(", ".join(parts))
 
    def top_items(g, positive):
        g = g[g['GAP'].abs() >= 0.5 * SCALE]   # 0.5K 미만 차이는 코멘트에서 제외
        g = g[g['GAP'] > 0].sort_values('GAP', ascending=False) if positive else g[g['GAP'] < 0].sort_values('GAP')
        return ", ".join(f"{i} {_fmt_k(r['GAP'])}" for i, r in g.head(top_n).iterrows()) or "없음"
 
    for fc in fcs:
        s = fc_short(fc)
        for by, by_label in [('CPS', 'CPS'), ('Project', '프로젝트')]:
            g = build_gap_table(raw_df, year, month, by, fc)
            if g.empty: continue
            lines.append(f"[당월 {s} 대비 · {by_label}] 초과: {top_items(g, True)} / 미달: {top_items(g, False)}")
    return lines
 
def render_kpi_tiles(kpi, year, month):
    fcs = get_fc_cols(year, month)
    for p in kpi.index[:2]:
        st.markdown(f"**{p}**")
        cols = st.columns(1 + len(fcs))
        cols[0].metric(U("ACT (K€)"), f"{kpi.loc[p, 'ACT'] / SCALE:,.0f}")
        for i, fc in enumerate(fcs, 1):
            s = fc_short(fc)
            cols[i].metric(f"{s} 대비 달성률", f"{kpi.loc[p, achi_col(fc)]:.0%}",
                           delta=U(f"{kpi.loc[p, f'GAP vs {s}'] / SCALE:+,.0f} K€"))
 
def kpi_to_display(kpi):
    out = kpi.copy()
    for c in out.columns:
        out[c] = out[c].map(lambda v: f"{v:.0%}") if 'ACHI' in c else out[c].map(lambda v: f"{v / SCALE:,.0f}")
    return out
 
def _export_label(v):
    s = str(v)
    s = s.replace('GRAND_TOTAL_MERGE_START', '').replace('GRAND_TOTAL_MERGE_DEL', '')
    s = re.sub(r'_Subtotal_숨김$', ' 소계', s)
    return U(s.replace('_소계', ' 소계'))
 
def to_excel_report(df_dict, kpi, commentary, year, month, notes=None):
    """보고용 엑셀: 1) Summary 시트(KPI+코멘트) 2) 각 리포트 시트
    - 숫자를 문자열이 아닌 숫자(K€)로 저장 → 엑셀에서 바로 합계·차트 가능
    - ACHI는 % 서식, 금액은 #,##0 서식, 머리글/인덱스 틀 고정"""
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        wb = writer.book
        f_title = wb.add_format({'bold': True, 'font_size': 14, 'font_color': '#002060'})
        f_sub = wb.add_format({'italic': True, 'font_color': '#595959'})
        f_hdr = wb.add_format({'bold': True, 'bg_color': '#002060', 'font_color': 'white', 'border': 1, 'align': 'center'})
        f_k = wb.add_format({'num_format': '#,##0', 'border': 1})
        f_pct = wb.add_format({'num_format': '0%', 'border': 1})
        f_idx = wb.add_format({'bold': True, 'border': 1, 'font_color': '#002060'})
        f_txt = wb.add_format({'text_wrap': True, 'valign': 'top'})
 
        ws = wb.add_worksheet('Summary')
        writer.sheets['Summary'] = ws
        fcs = get_fc_cols(year, month)
        ws.write(0, 0, f"매출 보고서 {year}.{month:02d}", f_title)
        ws.write(1, 0, U(f"비교 기준: {' · '.join(fcs)} 대비 ACT (1~7월: 전년 FC3·FC1 표시, 달성률 FC1 / 8~12월: FC1·FC3 표시, 달성률 FC3), 단위 K€"), f_sub)
        ws.write(3, 0, '구간', f_hdr)
        for j, c in enumerate(kpi.columns, 1): ws.write(3, j, c, f_hdr)
        for i, (p, r) in enumerate(kpi.iterrows(), 4):
            ws.write(i, 0, p, f_idx)
            for j, c in enumerate(kpi.columns, 1):
                ws.write_number(i, j, float(r[c]) if 'ACHI' in c else float(r[c]) / SCALE, f_pct if 'ACHI' in c else f_k)
        row0 = 4 + len(kpi) + 1
        ws.write(row0, 0, '주요 코멘트', f_title)
        for k, line in enumerate(commentary, row0 + 1):
            ws.merge_range(k, 0, k, 10, U(f"• {line}"), f_txt)
            ws.set_row(k, 30)
        ws.set_column(0, 0, 18); ws.set_column(1, len(kpi.columns), 14)
 
        for sheet_name, original_df in df_dict.items():
            df = original_df.copy()
            if isinstance(df.index, pd.MultiIndex):
                df.index = pd.MultiIndex.from_tuples([tuple(_export_label(x) for x in t) for t in df.index], names=df.index.names)
            else:
                df.index = pd.Index([_export_label(x) for x in df.index], name=df.index.name)
            pct_cols = [c for c in df.columns if 'ACHI' in str(c)]
            val_cols = [c for c in df.columns if c not in pct_cols]
            raw = sheet_name in RAW_VALUE_SHEETS      # PE/Core Sales Revenue 시트는 실제값(€)
            if raw:
                relabel = lambda x: str(x).replace(f'({UNIT})', f'({RAW_UNIT})')
                df.index = pd.MultiIndex.from_tuples([tuple(relabel(x) for x in t) for t in df.index], names=df.index.names) \
                    if isinstance(df.index, pd.MultiIndex) else pd.Index([relabel(x) for x in df.index], name=df.index.name)
            df[val_cols] = df[val_cols].apply(pd.to_numeric, errors='coerce') / (1.0 if raw else SCALE)
 
            styler = df.style
            styler = apply_common_styles(styler, apply_hkmc_color=True, is_export=True)
            if val_cols: styler = styler.set_properties(subset=val_cols, **{'number-format': '#,##0'})
            if pct_cols: styler = styler.set_properties(subset=pct_cols, **{'number-format': '0%'})
            # 머리글: 남색 배경 + ACT만 노란 글씨 (화면 표와 동일)
            hdr = lambda v: f"background-color: #002060; font-weight: bold; color: {'#FFFF00' if str(v) == 'ACT' else '#FFFFFF'};"
            styler = styler.map_index(hdr, axis=1) if hasattr(styler, 'map_index') else styler.applymap_index(hdr, axis=1)
            name = sheet_name[:31]
            styler.to_excel(writer, sheet_name=name)
            w = writer.sheets[name]
            w.set_column(0, df.index.nlevels - 1, 16)
            w.set_column(df.index.nlevels, df.index.nlevels + len(df.columns), 12)
            hdr_rows = df.columns.nlevels + (1 if any(n for n in df.index.names) else 0)
            w.freeze_panes(hdr_rows, df.index.nlevels)
            if raw:
                w.write(hdr_rows + len(df) + 1, 0, U("단위: € (실제값)"), f_sub)
            if notes and notes.get(sheet_name):
                r0 = hdr_rows + len(df) + 3
                w.write(r0, 0, "설명", f_title)
                for k, line in enumerate(comment_plain(notes[sheet_name]), r0 + 1):
                    w.write(k, 0, U(line))
    return output.getvalue()
 
 
 
# ==========================================
# 5-2. 동적 분석 기능: 필터 / 드릴다운 / 워터폴 / 누적 진도 / 인터랙티브 표
# ==========================================
FILTER_DEFS = [  # (컬럼, 사이드바 라벨)
    ('CPS', 'CPS'),
    ('Business Type', '사업유형 (PE/Core)'),
    ('BIZ Type', 'DIRECT / COMM'),
    ('Group 2', '고객 (HYU/KIA/GM…)'),
    ('KOx', '법인 (KOx)'),
]
 
def render_filters(raw_df):
    """사이드바 공통 필터. 아무것도 고르지 않으면 전체. 반환: (필터된 df, 적용된 필터 설명)"""
    st.sidebar.markdown("### 🔎 공통 필터")
    df, applied = raw_df, []
    for col, label in FILTER_DEFS:
        if col not in df.columns: continue
        opts = sorted([str(x) for x in raw_df[col].dropna().unique() if str(x).strip() != ''])
        sel = st.sidebar.multiselect(label, opts, key=f"flt_{col}", placeholder="전체")
        if sel:
            df = df[df[col].astype(str).isin(sel)]
            applied.append(f"{label.split(' (')[0]}: {', '.join(sel)}")
    if applied and st.sidebar.button("필터 초기화"):
        for col, _ in FILTER_DEFS: st.session_state.pop(f"flt_{col}", None)
        st.rerun()
    return df, applied
 
def _fc_act_pivot(df, year, month, by, fcs, ytd=False):
    d = df[(df['Year'] == year) & ((df['Month'] <= month) if ytd else (df['Month'] == month))]
    d = d[d['Desc.'].isin(value_cols(fcs))]
    if d.empty: return pd.DataFrame()
    p = d.pivot_table(index=by, columns='Desc.', values='Rev. (€)', aggfunc='sum').fillna(0)
    for c in value_cols(fcs):
        if c not in p.columns: p[c] = 0.0
    p = p[value_cols(fcs)]
    for fc in fcs:
        p[f'GAP vs {fc_short(fc)}'] = p['ACT'] - p[fc]
    for fc in achi_fcs(fcs):
        p[achi_col(fc)] = safe_ratio(p['ACT'], p[fc])
    return p[(p[value_cols(fcs)].abs().sum(axis=1)) > 0].sort_values('ACT', ascending=False)
 
def build_project_drill(df, year, month, cps, ytd=False, top_n=15):
    """선택 CPS의 프로젝트별 FC vs ACT (가로 막대) + 표"""
    fcs = get_fc_cols(year, month)
    p = _fc_act_pivot(df[df['CPS'].astype(str) == str(cps)], year, month, 'Project', fcs, ytd)
    if p.empty: return None, p
    show = p.head(top_n).iloc[::-1]
    colors = {fcs[0]: '#c7c7c7', 'ACT': '#1f77b4'}
    if len(fcs) > 1: colors[fcs[1]] = '#8ea9db'
    fig = go.Figure()
    for c in value_cols(fcs):
        name = 'ACT' if c == 'ACT' else fc_short(c)
        fig.add_bar(y=show.index.astype(str), x=show[c] / SCALE, name=name, orientation='h', marker_color=colors[c],
                    hovertemplate=f"%{{y}}<br>{name}: %{{x:,.0f}} K€<extra></extra>")
    scope = 'YTD' if ytd else MONTH_NAMES.get(month)
    fig.update_layout(barmode='group', height=max(300, 28 * len(show) * len(value_cols(fcs)) // 2 + 120),
                      title=f'[{cps} · {scope}] 프로젝트별 {" & ".join(fc_short(f) for f in fcs)} vs ACT (K€)',
                      plot_bgcolor='rgba(0,0,0,0)', margin=dict(l=20, r=20, t=50, b=20),
                      legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
    return unitize_fig(fig), p
 
def build_gap_waterfall(df, year, month, fc, by='CPS', ytd=False, top_n=8):
    """FC 합계 → 항목별 차이(GAP) → ACT 합계 워터폴. top_n 밖의 항목은 '기타'로 합산"""
    p = build_gap_table(df, year, month, by, fc, ytd=ytd)
    if p.empty: return None
    fc_total, act_total = p[fc].sum(), p['ACT'].sum()
    g = p['GAP'].reindex(p['GAP'].abs().sort_values(ascending=False).index)
    main, rest = g.head(top_n), g.iloc[top_n:]
    main = main.sort_values(ascending=False)
    labels = [f'{fc_short(fc)} 합계'] + [str(i) for i in main.index] + (['기타'] if len(rest) else []) + ['ACT 합계']
    vals = [fc_total] + list(main.values) + ([rest.sum()] if len(rest) else []) + [act_total]
    measure = ['absolute'] + ['relative'] * (len(vals) - 2) + ['total']
    fig = go.Figure(go.Waterfall(
        x=labels, y=[v / SCALE for v in vals], measure=measure,
        text=[f'{v / SCALE:,.0f}' if m != 'relative' else f'{v / SCALE:+,.0f}' for v, m in zip(vals, measure)],
        textposition='outside',
        increasing=dict(marker=dict(color='#2e7d32')), decreasing=dict(marker=dict(color='#c62828')),
        totals=dict(marker=dict(color='#002060')), connector=dict(line=dict(color='#bfbfbf'))))
    # 차이가 잘 보이도록 y축을 0이 아닌 누적 범위에 맞춰 확대
    levels = np.cumsum([fc_total] + list(vals[1:-1])) / SCALE
    lo, hi = min(levels.min(), act_total / SCALE), max(levels.max(), act_total / SCALE)
    if lo > 0:
        pad = max((hi - lo) * 0.6, hi * 0.02)
        fig.update_yaxes(range=[max(0, lo - pad), hi + pad])
    scope = f'YTD {MONTH_NAMES.get(month)}' if ytd else MONTH_NAMES.get(month)
    fig.update_layout(title=f'[{scope}] {fc_short(fc)} → ACT 차이 분해 ({by}별, K€)  |  달성률 {safe_ratio(act_total, fc_total):.0%}',
                      height=380, plot_bgcolor='rgba(0,0,0,0)', showlegend=False,
                      yaxis=dict(showgrid=True, gridcolor='#e6e6e6'), margin=dict(l=20, r=20, t=50, b=20))
    return unitize_fig(fig)
 
def build_cumulative_chart(df, year, month):
    """1~12월 누적: ACT(선택 월까지) vs FC1 누적 vs FC3 누적(8~12월 선택 시)"""
    fcs = get_fc_cols(year, month)
    d = df[df['Year'] == year]
    monthly = d[d['Desc.'].isin(value_cols(fcs))].pivot_table(index='Month', columns='Desc.', values='Rev. (€)', aggfunc='sum')
    monthly = monthly.reindex(range(1, 13)).fillna(0)
    for c in value_cols(fcs):
        if c not in monthly.columns: monthly[c] = 0.0
    cum = monthly.cumsum() / SCALE
    x = [MONTH_NAMES[m] for m in cum.index]
    fig = go.Figure()
    styles = {fcs[0]: dict(color='#7f7f7f', dash='dash')}
    if len(fcs) > 1: styles[fcs[1]] = dict(color='#8ea9db', dash='dot')
    for fc in fcs:
        fig.add_scatter(x=x, y=cum[fc], name=f'{fc_short(fc)} 누적', mode='lines', line=dict(width=2, **styles[fc]),
                        hovertemplate=f"%{{x}}<br>{fc_short(fc)} 누적: %{{y:,.0f}} K€<extra></extra>")
    act = cum['ACT'].where(cum.index <= month)
    fig.add_scatter(x=x, y=act, name='ACT 누적', mode='lines+markers', line=dict(color='#1f77b4', width=3),
                    hovertemplate="%{x}<br>ACT 누적: %{y:,.0f} K€<extra></extra>")
    fig.add_vline(x=month - 1, line=dict(color='#c00000', width=1, dash='dot'))
    if month >= FC3_START_MONTH:
        fig.add_vrect(x0=FC3_START_MONTH - 1.5, x1=11.5, fillcolor='#8ea9db', opacity=0.08, line_width=0,
                      annotation_text='FC3 구간', annotation_position='top left')
    fig.update_layout(title=f'{year} 누적 진도 (K€)', height=320, plot_bgcolor='rgba(0,0,0,0)',
                      yaxis=dict(showgrid=True, gridcolor='#e6e6e6'), margin=dict(l=20, r=20, t=50, b=20),
                      legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
    return unitize_fig(fig)
 
def to_interactive_frame(df):
    """리포트 표를 정렬·검색 가능한 평면 표(K€, %)로 변환"""
    out = df.copy()
    out.columns = [' | '.join(str(x) for x in c) if isinstance(c, tuple) else str(c) for c in out.columns]
    if isinstance(out.index, pd.MultiIndex):
        out.index = pd.MultiIndex.from_tuples([tuple(_export_label(x) for x in t) for t in out.index], names=out.index.names)
    else:
        out.index = pd.Index([_export_label(x) for x in out.index], name=out.index.name)
    out = out.reset_index()
    cfg = {}
    for c in out.columns:
        if 'ACHI' in c:
            out[c] = pd.to_numeric(out[c], errors='coerce') * 100
            cfg[c] = st.column_config.NumberColumn(c, format="%.0f%%")
        elif c not in (df.index.names or []) and pd.api.types.is_numeric_dtype(out[c]):
            out[c] = (out[c] / SCALE).round(0)
            cfg[c] = st.column_config.NumberColumn(c, format="localized")
    return out, cfg
 
 
# ==========================================
# 5-3. [추가] 월별 ACT·FC 콤보 차트 / Sales Revenue 설명란 / 엑셀 실제값 시트
# ==========================================
RAW_VALUE_SHEETS = {'PE_Biz_Detailed', 'Core_Biz_Detailed'}   # 엑셀에 K€가 아닌 실제값(€)으로 저장할 시트
 
def build_monthly_combo_chart(df, year, month):
    """1~12월 ACT vs 해당 월 기준 FC(1~7월 FC1, 8~12월 FC3) 막대 + 월 달성률 선"""
    from plotly.subplots import make_subplots
    yy = str(int(year))[-2:]
    d = df[df['Year'] == year]
    piv = d.pivot_table(index='Month', columns='Desc.', values='Rev. (€)', aggfunc='sum').reindex(range(1, 13)).fillna(0)
    for c in ['ACT', f'{yy} FC1', f'{yy} FC3']:
        if c not in piv.columns: piv[c] = 0.0
    months = list(range(1, 13))
    x = [MONTH_NAMES[m] for m in months]
    ref_vals, ref_names = [], []
    for m in months:
        use_fc3 = m >= FC3_START_MONTH and piv.loc[m, f'{yy} FC3'] != 0
        ref_vals.append(piv.loc[m, f'{yy} FC3'] if use_fc3 else piv.loc[m, f'{yy} FC1'])
        ref_names.append('FC3' if use_fc3 else 'FC1')
    ref = pd.Series(ref_vals, index=months) / SCALE
    act = (piv['ACT'] / SCALE).where(pd.Series(months, index=months) <= month)
    achi = [(act[m] / ref[m]) if (m <= month and ref[m] != 0) else None for m in months]
 
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    # FC는 한 막대로(월마다 기준 FC 색상), 범례는 FC1/FC3 각각 표시
    colors = ['#c7c7c7' if n == 'FC1' else '#8ea9db' for n in ref_names]
    fig.add_bar(x=x, y=ref, name='FC (기준)', marker_color=colors, showlegend=False,
                customdata=ref_names, hovertemplate="%{x} %{customdata}: %{y:,.0f} K€<extra></extra>")
    fig.add_scatter(x=[None], y=[None], mode='markers', marker=dict(symbol='square', size=12, color='#c7c7c7'), name='FC1 (1~7월 기준)')
    fig.add_scatter(x=[None], y=[None], mode='markers', marker=dict(symbol='square', size=12, color='#8ea9db'), name='FC3 (8~12월 기준)')
    fig.add_bar(x=x, y=act, name='ACT', marker_color='#002060',
                text=[f'{v:,.0f}' if pd.notna(v) else '' for v in act], textposition='outside', textfont=dict(size=10),
                hovertemplate="%{x} ACT: %{y:,.0f} K€<extra></extra>")
    fig.add_scatter(x=x, y=[a * 100 if a is not None else None for a in achi], name='달성률', mode='lines+markers+text',
                    line=dict(color='#c00000', width=2), marker=dict(size=7),
                    text=[f'{a:.0%}' if a is not None else '' for a in achi], textposition='top center',
                    textfont=dict(color='#c00000', size=10), hovertemplate="%{x} 달성률: %{y:.0f}%<extra></extra>",
                    secondary_y=True)
    fig.add_hline(y=100, line=dict(color='#c00000', width=1, dash='dot'), secondary_y=True)
    fig.update_layout(title=f'{year} 월별 ACT vs FC 및 달성률 (K€)', barmode='group', height=340,
                      plot_bgcolor='rgba(0,0,0,0)', margin=dict(l=20, r=20, t=50, b=60),
                      legend=dict(orientation="h", yanchor="top", y=-0.12, xanchor="center", x=0.5, font=dict(size=10)))
    # 막대는 아래쪽, 달성률 선은 위쪽에 오도록 두 축 범위를 나눔 (라벨 겹침 방지)
    bar_max = max([v for v in list(ref) + list(act.dropna()) if pd.notna(v)] + [1])
    pcts = [a * 100 for a in achi if a is not None] + [100]
    hi, lo = max(pcts), min(pcts); span = max(hi - lo, 20)
    fig.update_yaxes(showgrid=True, gridcolor='#e6e6e6', range=[0, bar_max * 1.75], secondary_y=False)
    fig.update_yaxes(showgrid=False, showticklabels=False, zeroline=False, range=[lo - 1.8 * span, hi + 0.35 * span], secondary_y=True)
    return unitize_fig(fig)
 
def _kc(v): return f"{v / SCALE:+,.0f}K.€"
 
def _biz_month_scope(df, biz_type, year, month):
    """Sales Revenue 표와 같은 범위 (PE: HYU/KIA, Core: HYU/KIA + GM)의 당월 데이터"""
    d = df[df['Business Type'].str.contains(biz_type, case=False, na=False) & (df['Year'] == year) & (df['Month'] == month)].copy()
    for c in ['Project', 'Group 1', 'Group 2', 'Item']:
        d[c] = d[c].fillna('').astype(str).str.strip()
    d['Project'] = d['Project'].replace({'': 'Unknown', 'nan': 'Unknown'})
    hk = d['Group 2'].isin(['HYU', 'KIA'])
    if biz_type == 'Power': return d[hk]
    gm = (d['Project'] == 'GM') | (d['Group 1'] == 'GM') | (d['Group 2'] == 'GM')
    return d[hk | gm]
 
def _project_gap(d, fc):
    d = d[d['Desc.'].isin([fc, 'ACT'])]
    if d.empty: return pd.DataFrame(columns=[fc, 'ACT', 'GAP'])
    p = d.pivot_table(index='Project', columns='Desc.', values='Rev. (€)', aggfunc='sum').fillna(0)
    for c in [fc, 'ACT']:
        if c not in p.columns: p[c] = 0.0
    p['GAP'] = p['ACT'] - p[fc]
    return p[(p[fc].abs() + p['ACT'].abs()) > 0]
 
def _pick_drivers(gaps, positive, share=0.8, max_n=5, min_abs=None):
    """달성률을 가장 잘 설명하는 상위 프로젝트: 해당 방향 합계의 share(80%)를 설명할 때까지, 최대 max_n개"""
    s = gaps[gaps > 0].sort_values(ascending=False) if positive else gaps[gaps < 0].sort_values()
    s = s[s.abs() >= (0.5 * SCALE if min_abs is None else min_abs)]
    out, cum, total = [], 0.0, s.sum()
    for k, v in s.items():
        out.append((k, v)); cum += v
        if len(out) >= max_n or abs(cum) >= abs(total) * share: break
    return out
 
def _line(k, v, fs): return f"{k}: {_kc(v)}, {fs}대비 매출 {'증가' if v > 0 else '감소'}"
 
def build_core_comment(df, year, month):
    fc = get_fc_cols(year, month)[-1]; fs = fc_short(fc)
    p = _project_gap(_biz_month_scope(df, 'Core', year, month), fc)
    if p.empty: return []
    act, fcv = p['ACT'].sum(), p[fc].sum()
    if fcv == 0: return [f"**Core Biz {MONTH_NAMES[month]}**: {fs} 값이 없어 달성률을 계산할 수 없습니다."]
    achi = safe_ratio(act, fcv); up = achi >= 1
    lines = [f"**Core Biz {MONTH_NAMES[month]} ACHI {achi:.0%}** ({fs}대비 {_kc(act - fcv)})"]
    lines += [_line(k, v, fs) for k, v in _pick_drivers(p['GAP'], up)]
    off = _pick_drivers(p['GAP'], not up, max_n=3)
    if off:
        lines.append(f"*{'증가분을 일부 상쇄한 감소' if up else '감소분을 일부 상쇄한 증가'}*")
        lines += [_line(k, v, fs) for k, v in off]
    return lines
 
PE_ITEM_GROUPS = [('ICCU1 & VCMS', ['ICCU1', 'VCMS'], True),   # True: 모든 프로젝트 설명
                  ('ICCU2', ['ICCU2'], False)]                 # False: 주요 기여 프로젝트만
 
def build_pe_comment(df, year, month):
    fc = get_fc_cols(year, month)[-1]; fs = fc_short(fc)
    d = _biz_month_scope(df, 'Power', year, month)
    d['Item'] = d['Item'].str.upper()
    lines = []
    for label, items, all_projects in PE_ITEM_GROUPS:
        g = d[d['Item'].isin(items)]
        p = _project_gap(g, fc)
        if p.empty: continue
        act, fcv = p['ACT'].sum(), p[fc].sum()
        achi = safe_ratio(act, fcv); up = achi >= 1
        achi_txt = f"{fs}대비 {achi:.0%}" if fcv != 0 else f"{fs} 없음"
        lines.append(f"**{label}** : {_kc(act - fcv)}, {achi_txt}")
        # 프로젝트별 당월 판매 수량 (ACT 기준, 아이템마다)
        qa = g[g['Desc.'] == 'ACT']
        pq = pd.to_numeric(qa["Q'ty"], errors='coerce').fillna(0).groupby([qa['Project'], qa['Item']]).sum()
        # 프로젝트·아이템별 FC 대비 차이 (ACT - FC)
        gi = g[g['Desc.'].isin([fc, 'ACT'])].pivot_table(index=['Project', 'Item'], columns='Desc.', values='Rev. (€)', aggfunc='sum').fillna(0)
        for c in [fc, 'ACT']:
            if c not in gi.columns: gi[c] = 0.0
        igap = gi['ACT'] - gi[fc]
        def pline(k, v):
            its = [it for it in items if (k, it) in igap.index or (k, it) in pq.index]
            q = " ".join(f"({i}) {it}: {pq.get((k, it), 0):,.0f}대 판매 ({_kc(igap.get((k, it), 0))})" for i, it in enumerate(its, 1))
            return f"{k}: {_kc(v)} {q}"
        if all_projects:
            s = p['GAP'].sort_values(ascending=not up)   # 달성: 증가 큰 순 / 미달: 감소 큰 순
            lines += [pline(k, v) for k, v in s.items()]
        else:
            lines += [pline(k, v) for k, v in _pick_drivers(p['GAP'], up)]
            off = _pick_drivers(p['GAP'], not up, max_n=3)
            if off:
                lines.append(f"*{'일부 상쇄(감소)' if up else '일부 상쇄(증가)'}*")
                lines += [pline(k, v) for k, v in off]
    return lines
 
def render_comment_box(lines):
    if not lines: return ""
    with st.container(border=True):
        lines = [U(l) for l in lines]
        st.markdown("📝 **설명**  \n" + "  \n".join(lines))
    body = "<br>".join(re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', re.sub(r'(?<!\*)\*([^*]+)\*(?!\*)', r'<i>\1</i>', l)) for l in lines)
    return f'<div style="border:1px solid #8ea9db; border-radius:6px; padding:8px 12px; margin:-6px 0 14px 0; font-size:12px; line-height:1.6;"><b>📝 설명</b><br>{body}</div>'
 
def comment_plain(lines): return [U(re.sub(r'\*+', '', l)) for l in lines]
 
# ==========================================
# 5-1. [추가] 연도별·월별 매출 분석 메뉴
#    - FC와 무관하게 실적(Desc. == 'ACT')만 집계. 기존 '매출 보고서' 함수·전역 변수와 분리되어 있음
#    - 증감률은 두 해 모두 실적이 있는 달끼리만 비교 (진행 중인 해를 전년 12개월과 비교하지 않음)
# ==========================================
MENU_FC, MENU_YM = "매출 보고서 (FC 대비)", "연도별·월별 매출 분석"
YM_DIMS = {'고객 (Group 2)': 'Group 2', 'PE / Core': 'Business Type', 'CPS': 'CPS', 'Item': 'Item',
           '법인 (KOx)': 'KOx', 'DIRECT / COMM': 'BIZ Type', '프로젝트': 'Project'}
YM_TIDY_DIMS = ['Business Type', 'BIZ Type', 'Group 1', 'Group 2', 'CPS', 'Project', 'Item', 'KOx']
YM_MEASURE_COLS = ['Rev. (€)', 'Rev. ($)', 'Rev. ₩', "Q'ty"]
YM_BLANK = '(미지정)'
YM_COL_PREV, YM_COL_CURR = '#8ea9db', '#002060'
 
def ym_month_label(months):
    """[1,2,3,5] -> '1-3, 5월'"""
    runs = []
    for m in sorted(months):
        if runs and m == runs[-1][1] + 1: runs[-1][1] = m
        else: runs.append([m, m])
    return ', '.join(f'{a}' if a == b else f'{a}-{b}' for a, b in runs) + '월' if runs else '없음'
 
def ym_growth(curr, prev):
    """증감률. 비교 대상이 없거나 0 이하이면 계산하지 않음"""
    return curr / prev - 1 if pd.notna(curr) and pd.notna(prev) and prev > 0 else np.nan
 
def ym_tidy(df):
    """업로드 데이터 → 실적(ACT)만 연·월·구분별 1행으로 정리한 표"""
    d = df[(df['Desc.'].str.upper() == 'ACT') & df['Month'].between(1, 12)].copy()
    for c in YM_TIDY_DIMS:
        d[c] = d[c].fillna('').astype(str).str.strip().replace({'': YM_BLANK, 'nan': YM_BLANK, 'None': YM_BLANK, 'Unknown': YM_BLANK})
    out = d.groupby(['Year', 'Month'] + YM_TIDY_DIMS, as_index=False)[YM_MEASURE_COLS].sum()
    out = out[(out[YM_MEASURE_COLS] != 0).any(axis=1)]
    out.insert(2, 'Quarter', ((out['Month'] - 1) // 3 + 1).map(lambda q: f'{q}Q'))
    return out.reset_index(drop=True)
 
def ym_coverage(tidy, col):
    """연도별 실적이 있는 월 목록 {2025: [1..12], 2026: [1..11]} (필터 적용 전 데이터로 판단)"""
    s = tidy[tidy[col] != 0]
    return {int(y): sorted(int(m) for m in g.unique()) for y, g in s.groupby('Year')['Month']}
 
def ym_sum(tidy, col, year, months):
    return float(tidy.loc[(tidy['Year'] == year) & tidy['Month'].isin(months), col].sum())
 
def ym_common(cov, year):
    return sorted(set(cov.get(year, [])) & set(cov.get(year - 1, [])))
 
def ym_yearly_table(tidy, col, cov):
    rows = {}
    for y, months in sorted(cov.items()):
        common = ym_common(cov, y)
        total = ym_sum(tidy, col, y, months)
        r = {'실적 월': ym_month_label(months), '매출액': total, '월평균': total / len(months)}
        for q in range(4):
            qm = [m for m in range(q * 3 + 1, q * 3 + 4) if m in months]
            r[f'{q + 1}Q'] = ym_sum(tidy, col, y, qm) if qm else np.nan
        curr, prev = (ym_sum(tidy, col, y, common), ym_sum(tidy, col, y - 1, common)) if common else (np.nan, np.nan)
        r.update({'비교 구간': ym_month_label(common) if common else '-', '전년 동기간': prev, '증감': curr - prev, '증감률': ym_growth(curr, prev)})
        rows[f'{y}년'] = r
    out = pd.DataFrame.from_dict(rows, orient='index')
    out.index.name = '연도'
    return out
 
def ym_monthly_table(tidy, col, cov, year):
    """기준 연도와 전년의 월별 비교표 (분기 소계, 연간 합계, 동기간 누계 포함)"""
    pm, cm = cov.get(year - 1, []), cov.get(year, [])
    common = ym_common(cov, year)
    p_name, c_name = f'{year - 1}년', f'{year}년'
    rows = {}
    def add(label, p, c, comparable):
        rows[label] = {p_name: p, c_name: c, '증감': c - p if comparable else np.nan, '증감률': ym_growth(c, p) if comparable else np.nan}
    def add_sum(label, months):
        ps, cs = [m for m in months if m in pm], [m for m in months if m in cm]
        add(label, ym_sum(tidy, col, year - 1, ps) if ps else np.nan, ym_sum(tidy, col, year, cs) if cs else np.nan, bool(ps) and ps == cs)
    for m in range(1, 13):
        add_sum(f'{m}월', [m])
        if m in common:
            upto = [k for k in common if k <= m]
            p, c = ym_sum(tidy, col, year - 1, upto), ym_sum(tidy, col, year, upto)
            rows[f'{m}월'].update({f'누계 {p_name}': p, f'누계 {c_name}': c, '누계 증감률': ym_growth(c, p)})
        if m % 3 == 0: add_sum(f'{m // 3}Q 소계', [m - 2, m - 1, m])
    add_sum('연간 합계', range(1, 13))
    if common and not (common == pm == cm): add_sum(f'동기간 합계 ({ym_month_label(common)})', common)
    out = pd.DataFrame.from_dict(rows, orient='index')
    for c in [f'누계 {p_name}', f'누계 {c_name}', '누계 증감률']:
        if c not in out.columns: out[c] = np.nan
    out.index.name = '월'
    return out
 
def ym_fold(tidy, dim, col, year, top_n):
    """구분 항목이 많으면 기준 연도 매출 상위 top_n개만 남기고 '기타'로 묶음"""
    s = tidy[tidy['Year'].isin([year, year - 1])].groupby(dim)[col].sum().abs().sort_values(ascending=False)
    if top_n is None or len(s) <= top_n: return tidy
    keep = set(s.index[:top_n])
    out = tidy.copy()
    out[dim] = out[dim].where(out[dim].isin(keep), '기타 (나머지 합계)')
    return out
 
def ym_group_order(piv, by):
    order = piv[by].fillna(0).sort_values(ascending=False).index.tolist()
    return [x for x in order if not str(x).startswith('기타 (')] + [x for x in order if str(x).startswith('기타 (')]
 
def ym_group_yearly(tidy, dim, col, cov, year):
    """구분별 연도 매출 + 기준 연도의 동기간 증감·구성비"""
    years, common = sorted(cov), ym_common(cov, year)
    piv = tidy.pivot_table(index=dim, columns='Year', values=col, aggfunc='sum').reindex(columns=years).fillna(0.0)
    piv.columns = [f'{y}년' for y in years]
    piv = piv.loc[ym_group_order(piv, f'{year}년')]
    total = piv[f'{year}년'].sum()
    piv[f'{year}년 구성비'] = piv[f'{year}년'] / total if total else np.nan
    if common:
        same = lambda y: tidy[(tidy['Year'] == y) & tidy['Month'].isin(common)].groupby(dim)[col].sum().reindex(piv.index).fillna(0.0)
        c, p = same(year), same(year - 1)
        piv['전년 동기간'], piv['증감'] = p, c - p
        piv['증감률'] = [ym_growth(a, b) for a, b in zip(c, p)]
    piv.loc['합계'] = piv.sum(numeric_only=True)
    if common: piv.loc['합계', '증감률'] = ym_growth(c.sum(), p.sum())
    piv.index.name = dim
    return piv
 
def ym_group_monthly(tidy, dim, col, cov, year):
    """구분 × 연도 행, 1-12월 열 (최근 2개년)"""
    years = [y for y in (year - 1, year) if y in cov]
    d = tidy[tidy['Year'].isin(years)]
    piv = d.pivot_table(index=[dim, 'Year'], columns='Month', values=col, aggfunc='sum')
    groups = ym_group_order(d.pivot_table(index=dim, columns='Year', values=col, aggfunc='sum').reindex(columns=years), year)
    piv = piv.reindex(pd.MultiIndex.from_product([groups, years]), columns=range(1, 13)).fillna(0.0)
    total = pd.concat({'합계': piv.groupby(level=1).sum()})
    piv = pd.concat([piv, total])
    for y in years:
        for m in range(1, 13):
            if m not in cov[y]: piv.loc[piv.index.get_level_values(1) == y, m] = np.nan   # 실적 없는 달은 0이 아닌 빈칸
    piv.columns = [f'{m}월' for m in range(1, 13)]
    piv['합계'] = piv.sum(axis=1)
    piv.index = pd.MultiIndex.from_tuples([(g, f'{y}년') for g, y in piv.index], names=[dim, '연도'])
    return piv
 
def ym_commentary(tidy, col, cov, year, dim, dim_label, fmt):
    common = ym_common(cov, year)
    if not common: return []
    lines = []
    span = ym_month_label(common)
    c, p = ym_sum(tidy, col, year, common), ym_sum(tidy, col, year - 1, common)
    pct = lambda a, b: f"{ym_growth(a, b):+.1%}" if pd.notna(ym_growth(a, b)) else "증감률 계산 불가"
    lines.append(f"**연간:** {year}년 {span} 실적은 {fmt(c)}로 전년 동기간 {fmt(p)} 대비 {fmt(c - p, True)} ({pct(c, p)})입니다.")
    gaps = {m: ym_sum(tidy, col, year, [m]) - ym_sum(tidy, col, year - 1, [m]) for m in common}
    if len(common) >= 2:
        hi, lo = max(gaps, key=gaps.get), min(gaps, key=gaps.get)
        up = sum(v > 0 for v in gaps.values())
        parts = [f"비교한 {len(common)}개월 중 {up}개월이 전년 같은 달보다 많습니다."]
        if gaps[hi] > 0: parts.append(f"증가가 가장 큰 달은 {hi}월({fmt(gaps[hi], True)})입니다.")
        if gaps[lo] < 0: parts.append(f"감소가 가장 큰 달은 {lo}월({fmt(gaps[lo], True)})입니다.")
        lines.append("**월별:** " + " ".join(parts))
    if len(common) >= 6:
        last3 = common[-3:]
        c3, p3 = ym_sum(tidy, col, year, last3), ym_sum(tidy, col, year - 1, last3)
        g3, g = ym_growth(c3, p3), ym_growth(c, p)
        if pd.notna(g3) and pd.notna(g):
            word = '좋아지는' if g3 > g + 0.02 else '나빠지는' if g3 < g - 0.02 else '비슷한'
            lines.append(f"**최근 흐름:** 최근 3개월({ym_month_label(last3)})은 전년 대비 {g3:+.1%}로, 전체 비교 구간({g:+.1%})보다 {word} 흐름입니다."
                         if word != '비슷한' else f"**최근 흐름:** 최근 3개월({ym_month_label(last3)})은 전년 대비 {g3:+.1%}로, 전체 비교 구간({g:+.1%})과 비슷합니다.")
    same = lambda y: tidy[(tidy['Year'] == y) & tidy['Month'].isin(common)].groupby(dim)[col].sum()
    diff = same(year).sub(same(year - 1), fill_value=0).sort_values(ascending=False)
    ups, downs = diff[diff > 0].head(3), diff[diff < 0].sort_values().head(3)
    names = lambda s: ', '.join(f"{k} {fmt(v, True)}" for k, v in s.items())
    if len(diff) > 1 and (len(ups) or len(downs)):
        lines.append(f"**{dim_label}별 요인:** " + " / ".join(x for x in [f"증가 {names(ups)}" if len(ups) else '', f"감소 {names(downs)}" if len(downs) else ''] if x))
    return lines
 
def ym_layout(fig, title, height=340):
    fig.update_layout(title=title, height=height, plot_bgcolor='rgba(0,0,0,0)', margin=dict(l=20, r=20, t=50, b=20), bargap=0.3,
                      legend=dict(orientation='h', yanchor='bottom', y=1.0, xanchor='right', x=1, title_text=''))
    return fig
 
def ym_yearly_chart(yearly, cov, year, scale, unit):
    v = yearly['매출액'] / scale
    x = [f"{i}<br>({m})" if len(cov[int(i[:-1])]) < 12 else i for i, m in zip(yearly.index, yearly['실적 월'])]
    fig = go.Figure(go.Bar(x=x, y=v, marker_color=[YM_COL_CURR if i == f'{year}년' else YM_COL_PREV for i in yearly.index],
                           text=[f'{a:,.0f}' for a in v], textposition='outside', cliponaxis=False, width=0.5,
                           hovertemplate="%{x}: %{y:,.0f} " + unit + "<extra></extra>"))
    fig.update_xaxes(type='category')
    fig.update_yaxes(gridcolor='#e6e6e6', range=[min(0, v.min() * 1.15), max(v.max() * 1.15, 1)])
    return ym_layout(fig, f'연도별 매출액 ({unit})')
 
def ym_monthly_chart(monthly, year, scale, unit):
    x = [f'{m}월' for m in range(1, 13)]
    fig = go.Figure()
    for y, color in [(year - 1, YM_COL_PREV), (year, YM_COL_CURR)]:
        v = monthly.loc[x, f'{y}년'] / scale
        fig.add_bar(x=x, y=v, name=f'{y}년', marker_color=color, hovertemplate=f"{y}년 " + "%{x}: %{y:,.0f} " + unit + "<extra></extra>")
    fig.update_yaxes(gridcolor='#e6e6e6')
    fig.update_layout(barmode='group', hovermode='x unified')
    return ym_layout(fig, f'월별 매출액 {year - 1}년 vs {year}년 ({unit})')
 
def ym_driver_chart(group_yearly, dim_label, year, span, scale, unit):
    d = group_yearly['증감'].drop('합계') / scale
    d = d[d.abs().round(2) > 0].sort_values()
    if d.empty: return None
    fig = go.Figure(go.Bar(x=d.values, y=[str(i) for i in d.index], orientation='h', marker_color=['#145A32' if v > 0 else '#B03A2E' for v in d],
                           text=[f'{v:+,.0f}' for v in d], textposition='outside', cliponaxis=False,
                           hovertemplate="%{y}: %{x:+,.0f} " + unit + "<extra></extra>"))
    pad = max(d.abs().max() * 0.18, 1)
    fig.update_xaxes(gridcolor='#e6e6e6', zeroline=True, zerolinecolor='#7f7f7f', range=[min(d.min(), 0) - pad, max(d.max(), 0) + pad])
    fig.update_yaxes(type='category', automargin=True)
    return ym_layout(fig, f'{dim_label}별 전년 동기간 대비 증감 ({year}년 {span}, {unit})', height=max(260, 90 + 30 * len(d)))
 
YM_TEXT_COLS = ('실적 월', '비교 구간')
def ym_is_pct(c): return '증감률' in str(c) or '구성비' in str(c)
def ym_is_total(label): return any(k in str(label) for k in ('합계', '소계')) and '나머지' not in str(label)
 
def ym_html(df, scale):
    """기존 보고서 표와 같은 모양(report-table)의 HTML 표"""
    import html as _h
    def cell(c, v):
        if c in YM_TEXT_COLS: return f'<td>{_h.escape(str(v))}</td>'
        if pd.isna(v): return '<td></td>'
        if '구성비' in str(c): return f'<td style="text-align:right">{v:.1%}</td>'
        if ym_is_pct(c):
            color, mark = ('#145A32', '▲') if v > 0 else ('#B03A2E', '▼') if v < 0 else ('#404040', '')
            return f'<td style="text-align:right"><span style="color:{color}">{v:+.1%} {mark}</span></td>'
        x = v / scale
        x = 0.0 if round(x) == 0 else x
        return f'<td style="text-align:right">{x:+,.0f}</td>' if c == '증감' else f'<td style="text-align:right">{x:,.0f}</td>'
    names = [str(n or '') for n in df.index.names]
    head = ''.join(f'<th>{_h.escape(n)}</th>' for n in names) + ''.join(f'<th>{_h.escape(str(c))}</th>' for c in df.columns)
    body, last = [], None
    for idx, row in zip(df.index, df.itertuples(index=False)):
        keys = idx if isinstance(idx, tuple) else (idx,)
        ths = ''
        if len(keys) == 2:
            if keys[0] != last:
                n = int((df.index.get_level_values(0) == keys[0]).sum())
                ths += f'<th class="row_heading" rowspan="{n}">{_h.escape(str(keys[0]))}</th>'
                last = keys[0]
            ths += f'<th class="row_heading">{_h.escape(str(keys[1]))}</th>'
        else:
            ths = f'<th class="row_heading">{_h.escape(str(keys[0]))}</th>'
        cls = ' class="total-row"' if ym_is_total(keys[0]) else ''
        body.append(f'<tr{cls}>{ths}' + ''.join(cell(c, v) for c, v in zip(df.columns, row)) + '</tr>')
    return f'<div class="table-container"><table class="report-table"><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'
 
def ym_excel(tables, tidy, comments, year, scale, unit, filters):
    """엑셀: 분석 시트(숫자 서식) + 엑셀 차트 + 피벗용 정리 데이터"""
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        wb = writer.book
        F = lambda **k: wb.add_format({'border': 1, 'border_color': '#d9d9d9', **k})
        hdr, title = F(bold=True, bg_color='#002060', font_color='white', align='center'), wb.add_format({'bold': True, 'font_size': 14, 'font_color': '#002060'})
        note = wb.add_format({'italic': True, 'font_color': '#595959'})
        fm = {(k, t): F(**({'num_format': n} if n else {}), **({'bold': True, 'bg_color': '#ffffe0'} if t else {}))
              for k, n in [('num', '#,##0'), ('diff', '+#,##0;-#,##0;0'), ('pct', '+0.0%;-0.0%;0.0%'), ('share', '0.0%'), ('txt', None)] for t in (False, True)}
        ws = wb.add_worksheet('요약')
        ws.write(0, 0, f'연도별·월별 매출 분석 (기준 연도 {year}년)', title)
        ws.write(1, 0, f"실적(ACT) 기준, 단위 {unit}. 증감률은 두 해 모두 실적이 있는 달끼리 비교" + (f". 필터: {' / '.join(filters)}" if filters else ''), note)
        for i, l in enumerate(comments, 3): ws.write(i, 0, '• ' + l.replace('**', ''))
        for name, df in tables.items():
            ws = wb.add_worksheet(name)
            nl = df.index.nlevels
            for j, n in enumerate(list(df.index.names) + list(df.columns)): ws.write(0, j, str(n or ''), hdr)
            for i, (idx, row) in enumerate(zip(df.index, df.itertuples(index=False)), 1):
                keys = idx if isinstance(idx, tuple) else (idx,)
                t = ym_is_total(keys[0])
                for j, k in enumerate(keys): ws.write_string(i, j, str(k), fm['txt', t])
                for j, (c, v) in enumerate(zip(df.columns, row), nl):
                    if c in YM_TEXT_COLS: ws.write_string(i, j, str(v), fm['txt', t])
                    elif pd.isna(v): ws.write_blank(i, j, None, fm['txt', t])
                    elif ym_is_pct(c): ws.write_number(i, j, float(v), fm['share' if '구성비' in str(c) else 'pct', t])
                    else: ws.write_number(i, j, float(v) / scale, fm['diff' if c == '증감' else 'num', t])
            ws.set_column(0, 0, 24); ws.set_column(1, nl + len(df.columns) - 1, 13)
            ws.freeze_panes(1, nl)
            if name in ('연도별', '월별_2개년'):
                ch = wb.add_chart({'type': 'column'})
                if name == '연도별':
                    k = 1 + list(df.columns).index('매출액')
                    ch.add_series({'name': [name, 0, k], 'categories': [name, 1, 0, len(df), 0], 'values': [name, 1, k, len(df), k],
                                   'fill': {'color': YM_COL_CURR}, 'data_labels': {'value': True}})
                    ch.set_legend({'none': True})
                else:
                    rows = [i for i, l in enumerate(df.index, 1) if re.fullmatch(r'\d+월', l)]
                    ref = lambda c: '=(' + ','.join(f"'{name}'!${chr(65 + c)}${r + 1}" for r in rows) + ')'
                    for c, color in [(1, YM_COL_PREV), (2, YM_COL_CURR)]:
                        ch.add_series({'name': [name, 0, c], 'categories': ref(0), 'values': ref(c), 'fill': {'color': color}})
                    ch.set_legend({'position': 'top'})
                ch.set_title({'name': f"{'연도별' if name == '연도별' else '월별'} 매출액 ({unit})", 'name_font': {'size': 12}})
                ch.set_y_axis({'num_format': '#,##0', 'major_gridlines': {'visible': True, 'line': {'color': '#e6e6e6'}}})
                ch.set_size({'width': 760, 'height': 320})
                ws.insert_chart(len(df) + 2, 0, ch)
        tidy.to_excel(writer, sheet_name='정리데이터', index=False)
        ws = writer.sheets['정리데이터']
        ws.set_column(0, tidy.shape[1] - 1, 14)
        ws.set_column(tidy.shape[1] - 4, tidy.shape[1] - 1, 16, wb.add_format({'num_format': '#,##0'}))
        ws.autofilter(0, 0, len(tidy), tidy.shape[1] - 1); ws.freeze_panes(1, 0)
    return output.getvalue()
 
def render_yearly_monthly_page(raw_df):
    tidy_all = ym_tidy(raw_df)
    if tidy_all.empty:
        st.warning("업로드한 데이터에 실적(Desc. = ACT) 행이 없습니다.")
        return
    # ---------- 사이드바: 보고 기준, 기준 연도, 필터 ----------
    measure = st.sidebar.selectbox("보고 기준", list(MEASURES), key='ym_measure')
    col, scale, unit, _ = MEASURES[measure]
    cov = ym_coverage(tidy_all, col)
    if not cov:
        st.warning(f"업로드한 데이터의 실적에 {measure} 값이 없습니다. 다른 보고 기준을 선택해 주세요.")
        return
    year = st.sidebar.selectbox("기준 연도 (전년과 월별 비교)", sorted(cov, reverse=True), key='ym_year')
    st.sidebar.markdown("### 🔎 필터")
    tidy, filters = tidy_all, []
    for label, c in YM_DIMS.items():
        sel = st.sidebar.multiselect(label, sorted(tidy_all[c].unique()), key=f'ym_flt_{c}', placeholder="전체")
        if sel:
            tidy = tidy[tidy[c].isin(sel)]
            filters.append(f"{label}: {', '.join(sel)}")
    if tidy[tidy['Year'].isin([year, year - 1])].empty:
        st.warning("선택한 필터에 해당하는 실적이 없습니다. 필터를 조정해 주세요.")
        return
 
    common, has_prev = ym_common(cov, year), (year - 1) in cov
    md = lambda s: s.replace('$', r'\$')      # 마크다운에서 $가 수식으로 바뀌지 않도록
    fmt = lambda v, sign=False: (f"{v / scale:+,.0f}" if sign else f"{v / scale:,.0f}") + unit
    st.caption(md(f"실적(ACT) 기준 · {measure} · 단위 {unit} · 증감률은 두 해 모두 실적이 있는 달끼리 비교" + (f" · 필터: {' / '.join(filters)}" if filters else "")))
    st.caption("업로드 파일의 실적 범위: " + " · ".join(f"{y}년 {ym_month_label(m)}" for y, m in sorted(cov.items())))
    if not has_prev:
        st.info(f"업로드한 파일에 {year - 1}년 실적이 없어 전년 비교는 표시되지 않습니다. 전년 실적이 함께 들어 있는 파일을 올리면 자동으로 채워집니다.")
    elif not common:
        st.info(f"{year - 1}년과 {year}년에 함께 실적이 있는 달이 없어 전년 비교는 표시되지 않습니다.")
 
    yearly, monthly = ym_yearly_table(tidy, col, cov), ym_monthly_table(tidy, col, cov, year)
    if not has_prev: monthly = monthly[[f'{year}년']]
 
    # ---------- 요약 ----------
    st.subheader("📌 요약")
    curr_total = ym_sum(tidy, col, year, cov[year])
    k1, k2, k3, k4 = st.columns(4)
    k1.metric(md(f"{year}년 {ym_month_label(cov[year])} ({unit})"), f"{curr_total / scale:,.0f}")
    if common:
        c_s, p_s = ym_sum(tidy, col, year, common), ym_sum(tidy, col, year - 1, common)
        g = ym_growth(c_s, p_s)
        k2.metric(f"전년 동기간 대비 ({ym_month_label(common)})", f"{g:+.1%}" if pd.notna(g) else "-", delta=md(f"{(c_s - p_s) / scale:+,.0f} {unit}"))
    else:
        k2.metric("전년 동기간 대비", "-")
    k3.metric(md(f"월평균 ({unit})"), f"{curr_total / len(cov[year]) / scale:,.0f}")
    by_month = {m: ym_sum(tidy, col, year, [m]) for m in cov[year]}
    best = max(by_month, key=by_month.get)
    k4.metric(md(f"최대 매출 월 ({unit})"), f"{best}월 · {by_month[best] / scale:,.0f}")
    comment_box = st.container()
 
    # ---------- 연도별 / 월별 ----------
    c1, c2 = st.columns([2, 3])
    c1.plotly_chart(ym_yearly_chart(yearly, cov, year, scale, unit), use_container_width=True, key='ym_fig_year')
    if has_prev:
        c2.plotly_chart(ym_monthly_chart(monthly, year, scale, unit), use_container_width=True, key='ym_fig_month')
    st.subheader("📌 연도별 매출액")
    st.markdown(ym_html(yearly, scale), unsafe_allow_html=True)
    st.subheader(f"📌 월별 매출액 ({f'{year - 1}년 vs ' if has_prev else ''}{year}년)")
    st.markdown(ym_html(monthly, scale), unsafe_allow_html=True)
 
    # ---------- 구분별 ----------
    st.markdown("---")
    dim_label = st.radio("구분 기준", list(YM_DIMS), horizontal=True, key='ym_dim')
    dim = YM_DIMS[dim_label]
    folded = ym_fold(tidy, dim, col, year, 15)
    g_year, g_month = ym_group_yearly(folded, dim, col, cov, year), ym_group_monthly(folded, dim, col, cov, year)
    if common:
        fig = ym_driver_chart(g_year, dim_label, year, ym_month_label(common), scale, unit)
        if fig is not None: st.plotly_chart(fig, use_container_width=True, key='ym_fig_driver')
    st.subheader(f"📌 {dim_label}별 연도 매출액")
    st.markdown(ym_html(g_year, scale), unsafe_allow_html=True)
    st.subheader(f"📌 {dim_label}별 월 매출액")
    st.markdown(ym_html(g_month, scale), unsafe_allow_html=True)
 
    comments = ym_commentary(tidy, col, cov, year, dim, dim_label, fmt)
    if comments: comment_box.markdown(md("\n".join(f"- {c}" for c in comments)))
 
    # ---------- 정리 데이터 / 내보내기 ----------
    with st.expander(f"🗂️ 정리 데이터 보기 (연·월·구분별 {len(tidy):,}행)"):
        st.dataframe(tidy, use_container_width=True, hide_index=True)
    tables = {'연도별': yearly, '월별_2개년': monthly,
              '구분별_연도': ym_group_yearly(tidy, dim, col, cov, year), '구분별_월': ym_group_monthly(tidy, dim, col, cov, year)}
    suffix = {'Rev. (€)': '', 'Rev. ($)': '_USD', 'Rev. ₩': '_KRW', "Q'ty": '_QTY'}[col]
    st.download_button("📊 엑셀 내려받기 (분석 표 + 차트 + 정리 데이터)", data=ym_excel(tables, tidy, comments, year, scale, unit, filters),
                       file_name=f"Yearly_Monthly_Sales_{year}{suffix}.xlsx", use_container_width=True, key='ym_download')
 
# ==========================================
# 6. 메인: 매출 보고서
# ==========================================
menu = st.sidebar.radio("메뉴", [MENU_FC, MENU_YM], key="menu")
# 다른 메뉴에 가 있는 동안 화면에 없는 메뉴의 필터·보고 기준이 초기화되지 않도록 유지
for _k in list(st.session_state.keys()):
    if (str(_k).startswith('flt_') or _k in ('measure', 'item_sel')) if menu == MENU_YM else \
       (str(_k).startswith('ym_flt_') or _k in ('ym_measure', 'ym_year', 'ym_dim')):
        st.session_state[_k] = st.session_state[_k]
uploaded_file = st.sidebar.file_uploader("월간 회의용 엑셀 데이터를 업로드하세요.", type=['xlsx', 'xlsm', 'xlsb', 'xls'], key="sales_uploader")
 
if menu == MENU_YM:
    st.title("📅 연도별·월별 매출 분석")
    if uploaded_file: render_yearly_monthly_page(load_and_preprocess(uploaded_file))
    else: st.info("👈 좌측 메뉴에서 '월간 회의용 엑셀 파일'을 업로드하시면 연도별·월별 매출 분석이 생성됩니다.")
    st.stop()
 
st.title("📊 매출 보고서 (Monthly Report)")
 
if uploaded_file:
    raw_df = load_and_preprocess(uploaded_file)
    # ---------- 보고 기준 (통화 / 수량) ----------
    # 위젯은 사이드바 맨 아래에 그리고, 값은 세션 상태에서 먼저 읽음 (변경 시 재실행되며 바로 반영)
    MEASURE = st.session_state.get('measure', '매출 (€)')
    if MEASURE not in MEASURES: MEASURE = '매출 (€)'
    VALUE_COL, SCALE, UNIT, RAW_UNIT = MEASURES[MEASURE]
    IS_QTY = VALUE_COL == "Q'ty"
    if VALUE_COL != 'Rev. (€)':
        raw_df = raw_df.copy()
        raw_df['Rev. (€)'] = raw_df[VALUE_COL]   # 내부 계산 열에 선택한 기준 값을 넣어 모든 리포트에 적용
    years = sorted(raw_df['Year'].unique())
    selected_year = st.sidebar.selectbox("연도", years, index=len(years)-1 if years else 0)
    months_avail = sorted(raw_df.loc[raw_df['Year'] == selected_year, 'Month'].unique())
    act_months = sorted(raw_df.loc[(raw_df['Year'] == selected_year) & (raw_df['Desc.'] == 'ACT'), 'Month'].unique())
    default_m = act_months[-1] if act_months else (months_avail[-1] if months_avail else 1)
    selected_month = st.sidebar.selectbox("월", months_avail, index=months_avail.index(default_m) if default_m in months_avail else 0)
 
    # ---------- [1] 공통 필터 ----------
    view_df, applied_filters = render_filters(raw_df)
    # [추가] Item 선택 (위젯은 사이드바 하단 '보고 기준' 아래, 값은 세션 상태에서 먼저 읽음)
    item_opts = sorted(x for x in raw_df['Item'].dropna().astype(str).str.strip().unique() if x not in ('', 'nan'))
    item_sel = [x for x in st.session_state.get('item_sel', []) if x in item_opts]
    if item_sel:
        view_df = view_df[view_df['Item'].astype(str).str.strip().isin(item_sel)]
        applied_filters = applied_filters + [f"Item: {', '.join(item_sel)}"]
 
    # ---------- [5] 표 옵션 ----------
    with st.sidebar.expander("⚙️ 표 옵션"):
        interactive_tables = st.toggle("정렬·검색 가능한 표로 보기", value=False)
        ACHI_BAND = st.slider("달성률 '보합(—)' 하한", 0.80, 1.00, 0.95, 0.01, format="%.2f")
        OTHERS_THRESHOLD = st.slider(U("Core HYU/KIA Others 합산 기준 (당월 ACT, K€)"), 0, 100, 10, 5) * SCALE
 
    fcs_sel = get_fc_cols(selected_year, selected_month)
    st.caption(U(f"보고 기준: {MEASURE} · 비교 기준: {' · '.join(fcs_sel)} 대비 ACT  (1\\~7월: 전년 FC3·FC1 표시, 달성률 FC1 / 8\\~12월: FC1·FC3 표시, 달성률 FC3) · 단위 K€")
               + (f"  ·  필터: {' / '.join(applied_filters)}" if applied_filters else ""))
    # FC는 기간으로 정한 라벨(Desc.)의 '보고 연도' 행에서 읽음 (예: 2026년 5월 → Desc.가 25 FC3·26 FC1인 2026년 행)
    missing = [fc for fc in fcs_sel if not ((raw_df['Desc.'] == fc) & (raw_df['Year'] == selected_year)).any()]
    if missing:
        st.warning(f"업로드한 데이터에 {selected_year}년 {', '.join(missing)} 자료(Desc.)가 없습니다. 해당 FC 수치는 0으로 표시됩니다.")
    # ---------- 보고 기준 위젯 (사이드바 하단) ----------
    st.sidebar.divider()
    st.sidebar.selectbox("보고 기준", list(MEASURES), index=list(MEASURES).index(MEASURE), key='measure',
                         help="매출(€·$·₩) 또는 수량(Q'ty)으로 모든 표·차트·설명을 만듭니다. 환율 환산(EX-RATE) 행은 € 기준에서만 표시됩니다.")
    st.sidebar.multiselect("Item", item_opts, key='item_sel', placeholder="전체",
                           help="선택한 Item만으로 모든 표·차트·설명·엑셀을 만듭니다. 비워 두면 전체입니다.")
    if view_df.empty:
        st.warning("선택한 필터에 해당하는 데이터가 없습니다. 필터를 조정해 주세요.")
        st.stop()
 
    reports_to_download = {}
    html_sections = []
 
    # ---------- 요약 ----------
    kpi = build_kpi_summary(view_df, selected_year, selected_month)
    commentary = build_commentary(view_df, selected_year, selected_month)
    st.subheader("📌 요약")
    render_kpi_tiles(kpi, selected_year, selected_month)
    st.markdown(U("\n".join(f"- {c}" for c in commentary)))
 
    # ---------- 추이 / [4] 누적 진도 ----------
    col1, col2 = st.columns(2)
    fig1 = None
    with col1:
        df_trend_data = build_trend_report(view_df, selected_year, selected_month)
        if not df_trend_data.empty:
            plot_df = df_trend_data.drop('TTL (K.€)').rename_axis('GRP').reset_index().melt(id_vars='GRP', var_name='Month', value_name='Rev')
            plot_df['Rev'] = plot_df['Rev'] / SCALE
            fig1 = px.bar(plot_df, x='Month', y='Rev', color='GRP', title=f'12 Months Revenue Trend by {TREND_GROUP_COL} (K.€)',
                          labels={'GRP': TREND_GROUP_COL, 'Rev': 'K.€'},
                          color_discrete_map={'HYU': '#002060', 'KIA': '#c00000', 'GM': '#7f7f7f', '(미지정)': '#d9d9d9'})
            fig1.update_layout(height=320, plot_bgcolor='rgba(0,0,0,0)', yaxis=dict(showgrid=True, gridcolor='#e6e6e6'),
                               margin=dict(l=20, r=20, t=40, b=20), legend_title_text='')
            st.plotly_chart(unitize_fig(fig1), use_container_width=True)
    with col2:
        fig_cum = build_monthly_combo_chart(view_df, selected_year, selected_month)   # 누적 진도 → 월별 ACT·FC + 달성률
        st.plotly_chart(fig_cum, use_container_width=True)
 
    # ---------- [2] FC vs ACT + 드릴다운 ----------
    st.subheader("📌 CPS별 FC 대비 ACT  ·  막대를 클릭하면 프로젝트 상세")
    fig2 = build_fc_vs_act_chart(view_df, selected_year, selected_month)
    clicked_cps = None
    if fig2 is not None:
        event = st.plotly_chart(fig2, use_container_width=True, on_select="rerun", selection_mode="points", key="fc_chart")
        try:
            pts = event.selection.points if event else []
            if pts: clicked_cps = str(pts[0].get('x'))
        except Exception:
            clicked_cps = None
    cps_opts = sorted(view_df['CPS'].dropna().astype(str).unique())
    dcol1, dcol2 = st.columns([3, 1])
    drill_opts = ['(선택 안 함)'] + cps_opts
    drill_cps = dcol1.selectbox("드릴다운 CPS", drill_opts,
                                index=drill_opts.index(clicked_cps) if clicked_cps in drill_opts else 0)
    drill_ytd = dcol2.radio("구간", ["당월", "YTD"], horizontal=True, key="drill_scope") == "YTD"
    if drill_cps != '(선택 안 함)':
        fig_d, tbl_d = build_project_drill(view_df, selected_year, selected_month, drill_cps, ytd=drill_ytd)
        if fig_d is None:
            st.info(f"{drill_cps}: 해당 구간 데이터가 없습니다.")
        else:
            st.plotly_chart(fig_d, use_container_width=True)
            t_show, t_cfg = to_interactive_frame(tbl_d)
            st.dataframe(t_show, column_config=t_cfg, use_container_width=True, hide_index=True)
 
    # ---------- [3] 차이 분해 워터폴 ----------
    st.subheader("📌 FC → ACT 차이 분해")
    w1, w2, w3, w4 = st.columns([1, 1, 1, 1])
    wf_fc = w1.radio("기준 FC", fcs_sel, index=len(fcs_sel) - 1, format_func=fc_short, horizontal=True, key="wf_fc")
    wf_ytd = w2.radio("구간", ["당월", "YTD"], horizontal=True, key="wf_scope") == "YTD"
    wf_by = w3.radio("분해 단위", ["CPS", "Project"], horizontal=True, key="wf_by",
                     format_func=lambda x: "CPS" if x == "CPS" else "프로젝트")
    wf_top = w4.slider("표시 항목 수", 3, 15, 8, key="wf_top")
    fig_wf = build_gap_waterfall(view_df, selected_year, selected_month, wf_fc, by=wf_by, ytd=wf_ytd, top_n=wf_top)
    if fig_wf is not None:
        st.plotly_chart(fig_wf, use_container_width=True)
    else:
        st.info("해당 구간에 비교할 데이터가 없습니다.")
 
    st.markdown("---")
 
    # ---------- 상세 표 ----------
    def show(title, html, key=None, df=None):
        st.subheader(U(f"📌 {title}"))
        if interactive_tables and df is not None:
            t_show, t_cfg = to_interactive_frame(df)
            st.dataframe(t_show, column_config=t_cfg, use_container_width=True, hide_index=True)
        else:
            st.markdown(html, unsafe_allow_html=True)
        html_sections.append((title, html))
        if key is not None: reports_to_download[key] = df
 
    if not df_trend_data.empty:
        show(f"Sales Revenue Trend ({TREND_GROUP_COL} 기준)", render_trend_html_table(df_trend_data), "12M_Trend_Report", df_trend_data)
 
    df_cps, p_col, c_col = build_summary_report(view_df, ['CPS'], selected_year, selected_month, 'TTL (K.€)')
    if not df_cps.empty:
        show("CPS별 매출액 요약", render_html_view(df_cps, c_col), "CPS_Summary", df_cps)
 
    df_biz_type, c_col = get_biz_type_detailed_report(view_df, selected_year, selected_month)
    if not df_biz_type.empty:
        show("DIRECT & COMMISSION 매출액 요약", render_html_view(df_biz_type, c_col, apply_color=True), "Biz_Type_Summary", df_biz_type)
 
    df_pe_raw = view_df[view_df['Business Type'].str.contains("Power", case=False, na=False)].copy()
    if not df_pe_raw.empty:
        df_pe_raw['Cust. GR'] = df_pe_raw['Group 2'].replace({'HYU': 'HKMC', 'KIA': 'HKMC'})
        df_pe_summary, p_col, c_col = build_summary_report(
            df_pe_raw[df_pe_raw['Cust. GR'] == 'HKMC'], ['Cust. GR', 'KOx'], selected_year, selected_month,
            total_label='PE Biz Rev. TTL (K.€)', sort_by_current_act=True, add_ex_rate=True)
        if not df_pe_summary.empty:
            show("Sales Revenue: Power Electronics", render_html_view(df_pe_summary, c_col, apply_color=True), "PE_HKMC_Summary", df_pe_summary)
 
    df_item_raw = view_df[view_df['Item'].isin(['ICCU1', 'ICCU2', 'VCMS'])]
    df_item, p_col, c_col = build_summary_report(df_item_raw, ['Item'], selected_year, selected_month, 'TTL (K.€)', index_names=['CPS'], sort_by_current_act=True)
    if not df_item.empty:
        show("PE Item 매출액 요약", render_html_view(df_item, c_col), "Item_Summary", df_item)
 
    df_core_grp, c_col = get_core_biz_summary_report(view_df, selected_year, selected_month)
    if not df_core_grp.empty:
        show("Core Biz Summary", render_html_view(df_core_grp, c_col, apply_color=True), "Core_Biz_Grp1_Summary", df_core_grp)
 
    sheet_notes = {}
    for filter_key, display_name in BIZ_CONFIG.items():
        df_biz, phase_names = get_biz_report(view_df, filter_key, selected_year, selected_month)
        if not df_biz.empty:
            key = f"{display_name.replace(' ', '_')}_Detailed"
            show(f"Sales Revenue: {display_name}", render_biz_html_table(df_biz, phase_names[0], apply_color=True), key, df_biz)
            # [추가] 설명란: PE = 아이템군별(ICCU1&VCMS 전체 프로젝트 / ICCU2 주요 프로젝트 + 판매 수량), Core = 달성률 설명 프로젝트
            note = (build_pe_comment if filter_key == 'Power' else build_core_comment)(view_df, selected_year, selected_month)
            note_html = render_comment_box(note)
            if note:
                t, h = html_sections[-1]
                html_sections[-1] = (t, h + note_html)
                sheet_notes[key] = note
 
    # ---------- [추가] Others 상세 (HYU/KIA별 Others에 합쳐진 프로젝트) ----------
    st.markdown("---")
    for filter_key, display_name in [('Power', BIZ_CONFIG['Power']), ('Core', BIZ_CONFIG['Core'])]:
        title = f"Others 상세: {display_name}"
        df_oth, oth_phases = get_others_detail_report(view_df, filter_key, selected_year, selected_month)
        if df_oth.empty:
            st.subheader(U(f"📌 {title}"))
            st.caption("Others로 합쳐진 프로젝트가 없습니다.")
            continue
        show(title, render_biz_html_table(df_oth, oth_phases[0], apply_color=True),
             f"{display_name.replace(' ', '_')}_Others_Detail", df_oth)
 
    # ---------- 내보내기 (현재 필터 기준) ----------
    if reports_to_download:
        st.write("---")
        st.subheader("📥 보고서 내보내기" + ("  (현재 필터 적용본)" if applied_filters else ""))
        if applied_filters:
            commentary = [f"필터: {' / '.join(applied_filters)}"] + commentary
        fname = f"Monthly_Closing_Report_{selected_year}_{selected_month:02d}" + ("" if VALUE_COL == "Rev. (€)" else "_" + {"Rev. ($)": "USD", "Rev. ₩": "KRW", "Q'ty": "QTY"}.get(VALUE_COL, ""))
        st.download_button("📊 엑셀 (요약 시트 + 상세, 숫자 서식)",
                           data=to_excel_report(reports_to_download, kpi, commentary, selected_year, selected_month, notes=sheet_notes),
                           file_name=f"{fname}.xlsx", use_container_width=True)
else:
    st.info("👈 좌측 메뉴에서 '월간 회의용 엑셀 파일'을 업로드하시면 요약 리포트가 생성됩니다.")
 
import re
import uuid
import datetime
import plotly.express as px
import plotly.graph_objects as go
 
# ==========================================
# 1. 페이지 설정 및 전역 변수 설정
# ==========================================
st.set_page_config(page_title="Sales Revenue & Price Report", layout="wide")
 
# ---- 보고 기준(통화/수량). 사이드바에서 변경. 내부 계산 열 'Rev. (€)'에 선택한 값이 들어감 ----
MEASURES = {  # 라벨: (원본 열, 표시 배율, 표시 단위, 실제값 단위)
    '매출 (€)': ('Rev. (€)', 1000, 'K.€', '€'),
    '매출 ($)': ('Rev. ($)', 1000, 'K.$', '$'),
    '매출 (₩)': ('Rev. ₩', 1_000_000, 'M.₩', '₩'),
    "수량 (Q'ty)": ("Q'ty", 1, '대', '대'),
}
MEASURE = '매출 (€)'
VALUE_COL, SCALE, UNIT, RAW_UNIT = MEASURES[MEASURE]
IS_QTY = False
 
def U(s):
    """화면/파일에 나가는 문자열의 단위 표기를 현재 보고 기준으로 바꿈 (기본 € 이면 그대로)"""
    if not isinstance(s, str) or MEASURE == '매출 (€)': return s
    s = s.replace('K.€', UNIT).replace('K€', UNIT).replace('€', RAW_UNIT)
    if IS_QTY:
        for o, n in [('Sales Revenue', "Sales Q'ty"), ('Revenue Trend', "Q'ty Trend"), ('Rev. TTL', "Q'ty TTL"),
                     ('매출액', '수량'), ('매출', '수량')]:
            s = s.replace(o, n)
    return s
 
def unitize_fig(fig):
    if fig is None or MEASURE == '매출 (€)': return fig
    if fig.layout.title and fig.layout.title.text: fig.layout.title.text = U(fig.layout.title.text)
    for tr in fig.data:
        if getattr(tr, 'hovertemplate', None): tr.hovertemplate = U(tr.hovertemplate)
        if getattr(tr, 'name', None): tr.name = U(tr.name)
        cd = getattr(tr, 'customdata', None)
        if cd is not None and len(cd) and isinstance(cd[0], str): tr.customdata = [U(x) for x in cd]
    for ax in ('yaxis', 'xaxis'):
        t = getattr(fig.layout, ax).title
        if t and t.text: t.text = U(t.text)
    return fig
 
ACHI_BAND = 0.95          # 달성률 '보합(—)' 표시 하한, 사이드바에서 조정
OTHERS_THRESHOLD = 10000  # Core Biz HYU/KIA 당월 ACT 미만 → Others 합산 (€), 사이드바에서 조정
MONTH_NAMES = {1:'Jan', 2:'Feb', 3:'Mar', 4:'Apr', 5:'May', 6:'Jun', 7:'Jul', 8:'Aug', 9:'Sep', 10:'Oct', 11:'Nov', 12:'Dec'}
BIZ_CONFIG = {"Power": "PE Biz", "Core": "Core Biz"}
 
# ==========================================
# 전역 CSS 주입
# ==========================================
GLOBAL_CSS = """<style>
.block-container { padding: 2rem 3rem; }
h1 { font-size: 1rem !important; margin-bottom: 0.3rem !important; padding-bottom: 0 !important; }
h3 { font-size: 1.1rem !important; margin-top: 0.4rem !important; margin-bottom: 0.3rem !important; color: #002060 !important; }
hr { margin-top: 0.3rem !important; margin-bottom: 0.3rem !important; border: none !important; border-top: 1px solid #d9d9d9 !important; }
div[data-testid="stForm"] { margin-top: 0rem !important; margin-bottom: 0.4rem !important; padding: 1rem !important; }
.table-container { overflow-x: auto; box-shadow: 2px 2px 10px rgba(0,0,0,0.1); margin-bottom: 1rem !important; padding: 2px !important; display: inline-block; width: auto; min-width: 100%; box-sizing: border-box; background-color: white; }
.report-table { border-collapse: collapse !important; font-family: 'Arial', sans-serif; font-size: 12px; width: 100%; background-color: white; margin: 0 !important; border: 2px solid #002060 !important; }
.report-table tr { border-bottom: none !important; }
.report-table td, .report-table th { border-bottom: none !important; border-top: none !important; }
.report-table th, .report-table td { max-width: 250px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.report-table thead th { background-color: #002060 !important; color: white !important; border: 1px solid #8ea9db !important; text-align: center !important; padding: 4px 3px !important; font-weight: 600 !important; font-size: 11.5px !important; position: sticky; top: 0; z-index: 10; }
.report-table td { border: 1px solid #d9d9d9; text-align: center; padding: 4px; vertical-align: middle; }
.report-table .row_heading { color: #002060 !important; text-align: left !important; padding-left: 10px !important; border: 1px solid #d9d9d9 !important; vertical-align: middle !important; font-weight: bold !important; }
.report-table tr.total-row th, .report-table tr.total-row td { background-color: #ffffe0 !important; color: #002060 !important; font-weight: bold !important; border-top: 2px solid #8ea9db !important; border-bottom: 2px solid #8ea9db !important; }
.report-table tr.total-row-hyu th, .report-table tr.total-row-hyu td { background-color: #e6f2ff !important; color: #002060 !important; font-weight: bold !important; border-top: 2px solid #8ea9db !important; border-bottom: 2px solid #8ea9db !important; }
.report-table tr.total-row-kia th, .report-table tr.total-row-kia td { background-color: #ffe6e6 !important; color: #002060 !important; font-weight: bold !important; border-top: 2px solid #8ea9db !important; border-bottom: 2px solid #8ea9db !important; }
.report-table tr.total-row-gm th, .report-table tr.total-row-gm td { background-color: #e6e6e6 !important; color: #002060 !important; font-weight: bold !important; border-top: 2px solid #8ea9db !important; border-bottom: 2px solid #8ea9db !important; }
.report-table tr.total-row-direct th, .report-table tr.total-row-direct td { background-color: #99caff !important; color: #002060 !important; font-weight: bold !important; border-top: 2px solid #8ea9db !important; border-bottom: 2px solid #8ea9db !important; }
.report-table tr.total-row-comm th, .report-table tr.total-row-comm td { background-color: #d0d0d0 !important; color: #002060 !important; font-weight: bold !important; border-top: 2px solid #8ea9db !important; border-bottom: 2px solid #8ea9db !important; }
.report-table thead th .act-hdr { color: #FFFF00 !important; }
.report-table tr.total-row-exrate th, .report-table tr.total-row-exrate td { background-color: #e2efda !important; color: #002060 !important; font-weight: bold !important; border-top: 2px solid #8ea9db !important; border-bottom: 2px solid #8ea9db !important; }
.report-table.biz-table .row_heading { text-align: center !important; padding-left: 4px !important; padding-right: 4px !important; }
.report-table th.level2, .report-table th.level3, .report-table.biz-table th.level2, .report-table.biz-table th.level3 { 
    width: 50px !important; min-width: 50px !important; max-width: 50px !important; padding-left: 2px !important; padding-right: 2px !important; text-align: center !important; font-size: 11px !important; white-space: normal !important; word-break: break-all !important; 
}
.report-table tbody tr { height: 15px !important; max-height: 15px !important; }
.report-table tbody td, .report-table tbody th { height: 15px !important; max-height: 15px !important; padding-top: 0px !important; padding-bottom: 0px !important; line-height: 15px !important; }
</style>"""
st.markdown(GLOBAL_CSS, unsafe_allow_html=True)
 
# ==========================================
# 2. 모든 함수 정의
# ==========================================
def clean_idx_tuple(t):
    """튜플 내의 NaN, None, 'nan' 등을 빈 문자열로 안전하게 정제"""
    res = []
    for x in t:
        if pd.isna(x):
            res.append('')
        else:
            s = str(x).strip()
            res.append('' if s.lower() in ['nan', 'nat', 'none'] else s)
    return tuple(res)
 
def get_trend_highlight_css(table_id):
    return f"<style>#{table_id} thead tr:nth-child(1) th:last-child {{ border-top: 4px solid #c00000 !important; border-left: 4px solid #c00000 !important; border-right: 4px solid #c00000 !important; }} #{table_id} tbody td:last-child {{ border-left: 4px solid #c00000 !important; border-right: 4px solid #c00000 !important; }} #{table_id} tbody tr:last-child td:last-child {{ border-bottom: 4px solid #c00000 !important; }}</style>"
 
def get_dynamic_highlight_css(table_id, df, highlight_phase):
    if not highlight_phase: return ""
    cols = list(df.columns)
    start_col, end_col = -1, -1
    act_col_idx = -1
    level0_cols = []
    
    for i, col in enumerate(cols):
        c0 = col[0] if isinstance(col, tuple) else str(col)
        if not level0_cols or level0_cols[-1] != c0: level0_cols.append(c0)
        
        if c0 == highlight_phase:
            if start_col == -1: start_col = i
            end_col = i
            if isinstance(col, tuple) and len(col) > 1 and col[1] == 'ACT':
                act_col_idx = i
            elif str(col) == 'ACT':
                act_col_idx = i
                
    if start_col == -1: return ""
 
    num_indices = df.index.nlevels
    target_th_row0 = num_indices + level0_cols.index(highlight_phase) + 1
    target_th_row1_start = start_col + 1
    target_th_row1_end = end_col + 1
    td_start = start_col + 1
    td_end = end_col + 1
    
    css = f"<style>\n"
    css += f"#{table_id} thead tr:nth-child(1) th:nth-child({target_th_row0}) {{ border-top: 5px solid #c00000 !important; border-left: 5px solid #c00000 !important; border-right: 5px solid #c00000 !important; }}\n"
    css += f"#{table_id} thead tr:nth-child(2) th:nth-child({target_th_row1_start}) {{ border-left: 5px solid #c00000 !important; }}\n"
    css += f"#{table_id} thead tr:nth-child(2) th:nth-child({target_th_row1_end}) {{ border-right: 5px solid #c00000 !important; }}\n"
    css += f"#{table_id} tbody td:nth-of-type({td_start}) {{ border-left: 5px solid #c00000 !important; }}\n"
    css += f"#{table_id} tbody td:nth-of-type({td_end}) {{ border-right: 5px solid #c00000 !important; }}\n"
    css += f"#{table_id} tbody tr:last-child td:nth-of-type(n+{td_start}):nth-of-type(-n+{td_end}) {{ border-bottom: 5px solid #c00000 !important; }}\n"
    
    # [수정] 현재 구간뿐 아니라 모든 구간(전월·당월·YTD·연간)의 ACT 머리글을 노란색으로
    #  (인라인 span 스타일이 배포 환경에서 빠져도 적용되도록 <style> 규칙으로 지정)
    for i, col in enumerate(cols):
        if (isinstance(col, tuple) and len(col) > 1 and col[1] == 'ACT') or str(col) == 'ACT':
            css += f"#{table_id} thead tr:nth-child(2) th:nth-child({i + 1}), #{table_id} thead tr:nth-child(2) th:nth-child({i + 1}) * {{ color: #FFFF00 !important; }}\n"
 
    css += f"</style>"
    return css
 
def get_numeric_cols(df): 
    return [col for col in df.columns if any(x in str(col) for x in ['FC3', 'FC1', 'ACT', 'ACHI'])]
 
def format_k_val(val):
    if pd.isna(val) or isinstance(val, str) or val == '': return val
    v = val / SCALE
    rounded_int = int(round(v, 0))
    if rounded_int == 0:
        v_rounded = round(v, 2)
        return str(v_rounded) if v_rounded != 0 else "0"
    return f"{rounded_int:,}"
 
def format_percentage_html(val):
    if pd.isna(val) or isinstance(val, str) or val == '': return val
    pct_str = f"{val:.0%}"
    shadow = "text-shadow: 1px 1px 1px rgba(0,0,0,0.3);"
    if ACHI_BAND <= val <= 1.0:
        bar_html = '<span style="display:inline-block; width:9.5px; height:2px; background-color:#404040; vertical-align:middle; margin-bottom:1px; margin-left:3px;"></span>'
        return f'<span style="color: #404040; font-style: italic;">{pct_str} {bar_html}</span>'
    elif val > 1.0: return f'<span style="color: #145A32; font-style: italic;">{pct_str} <span style="{shadow}">▲</span></span>'
    elif val > 0: return f'<span style="color: #B03A2E; font-style: italic;">{pct_str} <span style="{shadow}">▼</span></span>'
    return f'<span style="font-style: italic;">{pct_str}</span>'
 
def format_percentage_html_no_trend(val):
    if pd.isna(val) or isinstance(val, str) or val == '': return val
    return f'<span style="color: #000000; font-weight: bold; font-style: italic;">{val:.0%}</span>'
 
def apply_common_styles(styler, apply_hkmc_color=False, is_export=False):
    imp = "" if is_export else " !important"
    def style_row(row):
        row_str = str(row.name)
        base = ''
        if 'HYU_소계' in row_str: base = f'background-color: #e6f2ff{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
        elif 'KIA_소계' in row_str: base = f'background-color: #ffe6e6{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
        elif 'GM_소계' in row_str: base = f'background-color: #e6e6e6{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
        elif 'DIRECT_Subtotal_숨김' in row_str: base = f'background-color: #e6f2ff{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
        elif 'COMM_Subtotal_숨김' in row_str: base = f'background-color: #f2f2f2{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
        elif 'Unknown_Subtotal_숨김' in row_str: base = f'background-color: #ffffe0{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
        elif 'EX-RATE' in row_str: base = f'background-color: #e2efda{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
        elif 'GRAND_TOTAL_MERGE' in row_str or any(k in row_str for k in ['TTL', 'Total', '소계']): base = f'background-color: #ffffe0{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
        return [base] * len(row)
    
    styler.apply(style_row, axis=1)
    
    if hasattr(styler, 'apply_index'):
        def style_row_index(idx):
            res = []
            for label in idx:
                l = str(label)
                if 'HYU_소계' in l: res.append(f'background-color: #e6f2ff{imp}; color: #e6f2ff; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;')
                elif 'KIA_소계' in l: res.append(f'background-color: #ffe6e6{imp}; color: #ffe6e6; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;')
                elif 'GM_소계' in l: res.append(f'background-color: #e6e6e6{imp}; color: #e6e6e6; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;')
                elif 'DIRECT_Subtotal_숨김' in l: res.append(f'background-color: #e6f2ff{imp}; color: #e6f2ff; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;')
                elif 'COMM_Subtotal_숨김' in l: res.append(f'background-color: #f2f2f2{imp}; color: #f2f2f2; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;')
                elif 'Unknown_Subtotal_숨김' in l: res.append(f'background-color: #ffffe0{imp}; color: #ffffe0; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;')
                elif 'EX-RATE' in l: res.append(f'background-color: #e2efda{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;')
                elif 'GRAND_TOTAL_MERGE' in l or any(k in l for k in ['TTL', 'Total', '소계']): res.append(f'background-color: #ffffe0{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;')
                else: res.append('')
            return res
        styler.apply_index(style_row_index, axis=0)
    else:
        def highlight_total_index(val):
            l = str(val)
            if 'HYU_소계' in l: return f'background-color: #e6f2ff{imp}; color: #e6f2ff; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
            elif 'KIA_소계' in l: return f'background-color: #ffe6e6{imp}; color: #ffe6e6; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
            elif 'GM_소계' in l: return f'background-color: #e6e6e6{imp}; color: #e6e6e6; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
            elif 'DIRECT_Subtotal_숨김' in l: return f'background-color: #e6f2ff{imp}; color: #e6f2ff; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
            elif 'COMM_Subtotal_숨김' in l: return f'background-color: #f2f2f2{imp}; color: #f2f2f2; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
            elif 'Unknown_Subtotal_숨김' in l: return f'background-color: #ffffe0{imp}; color: #ffffe0; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
            elif 'EX-RATE' in l: return f'background-color: #e2efda{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
            elif 'GRAND_TOTAL_MERGE' in l or any(k in l for k in ['TTL', 'Total', '소계']): return f'background-color: #ffffe0{imp}; color: #002060; font-weight: bold; border-top: 2px solid #8ea9db; border-bottom: 2px solid #8ea9db;'
            return ''
        for i in range(styler.index.nlevels): styler.map_index(highlight_total_index, axis=0, level=i)
        
    if apply_hkmc_color:
        def color_index_cells(v):
            val_str = str(v)
            if val_str in ['HYU', 'HKMC']: return f'background-color: #e6f2ff{imp};'
            if val_str == 'KIA': return f'background-color: #ffe6e6{imp};'
            if val_str == 'GM': return f'background-color: #e6e6e6{imp};'
            return ''
        if hasattr(styler, 'map_index'): styler.map_index(color_index_cells, axis=0, level=0)
        elif hasattr(styler, 'applymap_index'): styler.applymap_index(color_index_cells, axis=0, level=0)
        
    return styler
 
def optimize_html_headers(html_str, df):
    try:
        thead_start, thead_end = html_str.find('<thead>'), html_str.find('</thead>')
        if thead_start == -1 or thead_end == -1: return html_str
        thead_html = html_str[thead_start:thead_end+8]
        tr_matches = list(re.finditer(r'<tr[^>]*>(.*?)</tr>', thead_html, re.IGNORECASE | re.DOTALL))
        if len(tr_matches) < 2: return html_str
        
        row0_inner, row1_inner = tr_matches[0].group(1), tr_matches[1].group(1)
        ths0 = re.findall(r'<th[^>]*>.*?</th>', row0_inner, re.IGNORECASE | re.DOTALL)
        ths1 = re.findall(r'<th[^>]*>.*?</th>', row1_inner, re.IGNORECASE | re.DOTALL)
        
        index_names = list(df.index.names)
        for i in range(df.index.nlevels):
            if i < len(ths0) and i < len(ths1):
                name = str(index_names[i]) if index_names[i] is not None else ""
                width_style = "width: 50px !important; min-width: 50px !important; max-width: 50px !important; padding-left: 2px !important; padding-right: 2px !important; white-space: normal !important;" if name in ['Con.', 'SOP'] else "min-width: 80px;"
                ths0[i] = f'<th rowspan="2" style="vertical-align: middle !important; text-align: center !important; background-color: #002060 !important; color: white !important; border: 1px solid #8ea9db !important; {width_style}">{name}</th>'
                ths1[i] = ''
        new_thead = f"<thead>\n<tr>{''.join(ths0)}</tr>\n<tr>{''.join(ths1)}</tr>\n</thead>"
        modified_html = html_str[:thead_start] + new_thead + html_str[thead_end+8:]
        
        modified_html = re.sub(r'(<th[^>]*>)\s*ACT\s*(</th>)', r'\1<span class="act-hdr" style="color: #FFFF00 !important;">ACT</span>\2', modified_html, flags=re.IGNORECASE)
        return modified_html
    except Exception: return html_str
 
def post_process_html_styles(html_str):
    if '<tbody>' not in html_str: return html_str
    def process_row(match):
        row = match.group(0)
        if 'HYU_소계' in row: row = re.sub(r'^<tr', r'<tr class="total-row-hyu"', row.replace('HYU_소계', ''))
        elif 'KIA_소계' in row: row = re.sub(r'^<tr', r'<tr class="total-row-kia"', row.replace('KIA_소계', ''))
        elif 'GM_소계' in row: row = re.sub(r'^<tr', r'<tr class="total-row-gm"', row.replace('GM_소계', ''))
        elif 'DIRECT_Subtotal_숨김' in row: row = re.sub(r'^<tr', r'<tr class="total-row-direct"', row.replace('DIRECT_Subtotal_숨김', '')) 
        elif 'COMM_Subtotal_숨김' in row: row = re.sub(r'^<tr', r'<tr class="total-row-comm"', row.replace('COMM_Subtotal_숨김', '')) 
        elif 'Unknown_Subtotal_숨김' in row: row = re.sub(r'^<tr', r'<tr class="total-row"', row.replace('Unknown_Subtotal_숨김', '')) 
        elif 'EX-RATE' in row: row = re.sub(r'^<tr', r'<tr class="total-row-exrate"', row)
        elif 'GRAND_TOTAL_MERGE_START' in row:
            row = re.sub(r'^<tr', r'<tr class="total-row"', row)
            label_match = re.search(r'GRAND_TOTAL_MERGE_START(.*?)</th', row)
            if label_match:
                row = re.sub(r'<th[^>]*>GRAND_TOTAL_MERGE_START.*?</th>\s*<th[^>]*>GRAND_TOTAL_MERGE_DEL</th>\s*<th[^>]*>GRAND_TOTAL_MERGE_DEL</th>\s*<th[^>]*>GRAND_TOTAL_MERGE_DEL</th>',
                             f'<th colspan="4" style="text-align: left !important; padding-left: 15px !important; background-color: #ffffe0 !important; color: #002060 !important; font-weight: bold !important; border-top: 2px solid #8ea9db !important; border-bottom: 2px solid #8ea9db !important;">{label_match.group(1).strip()}</th>', row, flags=re.DOTALL)
        elif any(k in row for k in ['TTL', 'Total', '소계']): row = re.sub(r'^<tr', r'<tr class="total-row"', row)
        return row
    parts = html_str.split('<tbody>', 1)
    return parts[0] + '<tbody>' + re.sub(r'<tr[^>]*>.*?</tr>', process_row, parts[1], flags=re.DOTALL)
 
 
@st.cache_data
def load_and_preprocess(file):
    name = getattr(file, 'name', '').lower()
    xl = pd.ExcelFile(file, engine='pyxlsb') if name.endswith('.xlsb') else pd.ExcelFile(file)
    sheets = xl.sheet_names
    df = pd.read_excel(xl, sheet_name=sheets[0], header=4).iloc[:, :26]
    if df.shape[1] < 26:
        st.error(f"첫 번째 시트 '{sheets[0]}'의 5행 머리글 아래 열이 {df.shape[1]}개뿐입니다. 26개 열(Year ~ Con.)이 필요합니다. "
                 f"전체 시트: {', '.join(map(str, sheets))}. 데이터 시트가 맨 앞에 있는지, 머리글이 5행에 있는지 확인해 주세요.")
        st.write("읽힌 머리글:", [str(c) for c in df.columns])
        st.stop()
    df.columns = ['Year', 'Month', 'Desc.', 'Date', 'STP', 'Customer', 'LK No.', "Q'ty",
                  'Rev. ($)', 'Rev. (€)', 'Rev. ₩', 'BIZ Type', 'Group 1', 'Group 2',
                  'Project', 'PF', 'Item', 'Source', 'KOx', 'Memo', 'CPS',
                  'EUR:USD', 'EUR:KRW', 'Business Type', 'Curr.', 'Con.']
 
    if 'BIZ Type' in df.columns:
        df['BIZ Type'] = df['BIZ Type'].replace(['COMM', 'comm', 'COMMERCIAL', 'commercial'], 'COMM').fillna('Unknown')
 
    df['Project'] = df['Project'].fillna('Unknown').astype(str).str.strip().replace({'nan': 'Unknown', 'None': 'Unknown', '': 'Unknown'})
    df['Con.'] = df['Con.'].fillna('').astype(str).str.strip().replace({'nan': '', 'None': ''})
    df['Group 1'] = df['Group 1'].fillna('').astype(str).str.strip().replace({'nan': '', 'None': ''})
    df['Group 2'] = df['Group 2'].fillna('').astype(str).str.strip().replace({'nan': '', 'None': ''})
    df['KOx'] = df['KOx'].fillna('').astype(str).str.strip().replace({'nan': '', 'None': ''})
    # [추가] Desc. 공백 정규화 ('26 FC1 ' 같은 값이 비교에서 빠지지 않도록)
    df['Desc.'] = df['Desc.'].astype(str).str.strip().str.replace(r'\s+', ' ', regex=True)
 
    sop_dict = {}
    if len(sheets) > 1:
        df_sop = pd.read_excel(xl, sheet_name=sheets[1])
        for k, v in zip(df_sop.iloc[:, 0], df_sop.iloc[:, 3]):
            if pd.notna(k):
                sop_dict[str(k).strip()] = v
 
    raw_sop = df['Project'].map(sop_dict)
    formatted_sop = pd.to_datetime(raw_sop, errors='coerce').dt.strftime('%Y.%m')
    df['SOP'] = formatted_sop.fillna(raw_sop.fillna('').astype(str)).replace({'nan': '', 'NaT': '', 'None': ''}).str.strip()
 
    df['Year'] = pd.to_numeric(df['Year'], errors='coerce')
    df['Month'] = pd.to_numeric(df['Month'], errors='coerce')
    df = df.dropna(subset=['Year', 'Month'])
    for c in ['Rev. (€)', 'Rev. ($)', 'Rev. ₩', "Q'ty"]:
        df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0)
 
    df.loc[(df['Item'] == 'VCMS') & (df['Source'] == 'KEM-KR'), 'Business Type'] = 'Power electronics'
    df.loc[(df['Item'] == 'VCMS') & (df['Source'] == 'KOASIA'), 'Business Type'] = 'Core Business'
 
    df = df.replace([np.inf, -np.inf], 0)
    df['Year'] = df['Year'].astype(int)
    df['Month'] = df['Month'].astype(int)
    df['Date'] = df['Date'].astype(str).str.replace('00:00:00', '').str.strip()
    return df
 
# ==========================================
# 3. FC 비교 기준 (핵심 규칙)
#    - FC1 : 1~7월 운영 기준 → 1~7월 리포트는 FC1 대비만 비교
#    - FC3 : 8~12월 운영 기준 → 8~12월 리포트는 FC1, FC3 모두 비교
#    - 연도 접두어('26')는 선택 연도에서 자동 생성 (하드코딩 제거)
# ==========================================
FC3_START_MONTH = 8
 
_CUR_YY = None   # 현재 보고 연도(2자리). fc_short에서 전년도 FC를 구분하는 데 사용
 
def get_fc_cols(year, month):
    """표시할 FC 목록. 마지막 항목이 달성률(ACHI)·EX-RATE 기준 FC.
    - 1~7월(FC1 기간): 전년도 FC3, 당해 FC1   예) 2026년 5월 → ['25 FC3', '26 FC1']
    - 8~12월(FC3 기간): 당해 FC1, 당해 FC3      예) 2026년 9월 → ['26 FC1', '26 FC3']"""
    global _CUR_YY
    yy = str(int(year))[-2:]
    _CUR_YY = yy
    if month >= FC3_START_MONTH:
        return [f'{yy} FC1', f'{yy} FC3']
    py = str(int(year) - 1)[-2:]
    return [f'{py} FC3', f'{yy} FC1']
 
def fc_short(fc):
    """'26 FC3' -> 'FC3'. 전년도 FC는 연도를 붙여 구분: '25 FC3' -> '25 FC3'"""
    parts = str(fc).split()
    if len(parts) == 2 and _CUR_YY is not None and parts[0] != _CUR_YY: return str(fc)
    return parts[-1]
 
def achi_col(fc): return f'ACHI % ({fc_short(fc)})'     # 'ACHI % (FC3)'
def value_cols(fcs): return list(fcs) + ['ACT']
def achi_fcs(fcs): return list(fcs)[-1:]                # 달성률·EX-RATE 기준: 1~7월 FC1, 8~12월 FC3
def metric_cols(fcs): return list(fcs) + ['ACT'] + [achi_col(f) for f in achi_fcs(fcs)]
 
def safe_ratio(num, den):
    if isinstance(num, pd.Series) or isinstance(den, pd.Series):
        return pd.Series(num).div(pd.Series(den)).replace([np.inf, -np.inf], 0).fillna(0)
    return num / den if den != 0 else 0.0
 
def fill_achi(target, phases, fcs):
    """target(dict 또는 Series)에 (phase, 'ACHI % (FCx)') = ACT / FCx 를 채움 (기준 FC 1개만)"""
    for p in phases:
        act = target.get((p, 'ACT'), 0)
        for fc in achi_fcs(fcs):
            target[(p, achi_col(fc))] = safe_ratio(act, target.get((p, fc), 0))
    return target
 
def phase_labels(year, month):
    prev_year, prev_month = (year - 1, 12) if month == 1 else (year, month - 1)
    m_str, pm_str = MONTH_NAMES.get(month, f'{month}'), MONTH_NAMES.get(prev_month, f'{prev_month}')
    phases = [f'{m_str}. {year}', f'YTD {m_str}. {year}', f'{year} TTL']
    return prev_year, prev_month, f'{pm_str}. {prev_year}', phases
 
def ordered_cols(prev_label, phases, fcs):
    return [(prev_label, 'ACT')] + [(p, c) for p in phases for c in metric_cols(fcs)]
 
def current_nonzero_mask(df, phase, fcs):
    m = pd.Series(False, index=df.index)
    for c in value_cols(fcs):
        if (phase, c) in df.columns: m |= df[(phase, c)].abs() >= 0.01
    return m
 
def ex_rate_fc_for_month(year, m):
    """환산 기준 FC: 실적 월 기준으로 1~7월은 FC1 환율, 8~12월은 FC3 환율"""
    yy = str(int(year))[-2:]
    return f'{yy} FC3' if m >= FC3_START_MONTH else f'{yy} FC1'
 
def calc_ex_rate_act(df_target, target_year, target_month_list, fc_label=None):
    """ACT를 FC 환율로 환산한 금액 합계.
    [수정] 보고 월이 아니라 '각 실적 월'에 따라 환율 기준 FC를 정함 (1~7월 FC1, 8~12월 FC3)
           → 8~12월 보고서의 YTD·연간에서도 1~7월 실적은 FC1 환율로 환산.
    [수정] FC 환율을 KOx별 첫 행 하나가 아니라 해당 월의 FC 행에서 읽음.
           해당 월 FC 환율이 없으면 같은 FC의 직전 월(같은 FC 구간 안) 환율을 쓰고, 그것도 없으면 환산하지 않음(ACT 그대로).
    fc_label 인자는 이전 호출과의 호환용으로 남겨 두었으며 사용하지 않음."""
    total_val = 0.0
    for kox in df_target['KOx'].unique():
        if pd.isna(kox) or kox == '': continue
        kox_df = df_target[(df_target['KOx'] == kox) & (df_target['Year'] == target_year)]
        rate_col = 'EUR:KRW' if kox in ['KOKOR', 'KEM-KR'] else 'EUR:USD'
 
        def first_rate(d):
            r = pd.to_numeric(d[rate_col], errors='coerce').replace(0, np.nan).dropna()
            return r.iloc[0] if not r.empty else np.nan
 
        for m in target_month_list:
            m_act_df = kox_df[(kox_df['Desc.'] == 'ACT') & (kox_df['Month'] == m)]
            act_sum = m_act_df['Rev. (€)'].sum()
            if act_sum == 0: continue
            act_rate = first_rate(m_act_df)
 
            fc = ex_rate_fc_for_month(target_year, m)
            start = FC3_START_MONTH if m >= FC3_START_MONTH else 1
            fc_rate = np.nan
            for mm in range(m, start - 1, -1):          # 해당 월 → 같은 FC 구간의 직전 월 순으로 찾음
                fc_rate = first_rate(kox_df[(kox_df['Desc.'] == fc) & (kox_df['Month'] == mm)])
                if pd.notna(fc_rate): break
 
            if pd.notna(fc_rate) and pd.notna(act_rate) and act_rate != 0:
                total_val += act_sum * (fc_rate / act_rate)
            else:
                total_val += act_sum
    return total_val
 
def build_ex_rate_rows(df_target, year, month, phases, fcs, base_total, index_names, pad=' '):
    """'FCx EX-RATE' 행 생성 (1~7월 보고: FC1 EX-RATE / 8~12월 보고: FC3 EX-RATE, 1행).
    환율은 실적 월별로 1~7월 FC1, 8~12월 FC3 적용(calc_ex_rate_act). 달성률 분모는 행 이름의 FC 합계."""
    if MEASURE != '매출 (€)': return []   # 환율 환산은 € 매출 기준에서만 의미가 있음
    month_lists = {phases[0]: [month], phases[1]: list(range(1, month + 1)), phases[2]: list(range(1, 13))}
    index_names = list(index_names)
    rows = []
    for fc in achi_fcs(fcs):
        row = pd.Series(np.nan, index=base_total.index)
        for p in phases:
            act_val = calc_ex_rate_act(df_target, year, month_lists[p], fc)
            row[(p, 'ACT')] = act_val
            row[(p, achi_col(fc))] = safe_ratio(act_val, base_total.get((p, fc), 0))
        label = f'{fc_short(fc)} EX-RATE'
        if len(index_names) > 1:
            idx = pd.MultiIndex.from_tuples([tuple([label] + [pad] * (len(index_names) - 1))], names=index_names)
        else:
            idx = pd.Index([label], name=index_names[0])
        rows.append(pd.DataFrame([row], index=idx))
    return rows
 
# ==========================================
# 4. 리포트 생성 함수
# ==========================================
def build_summary_report(df_sub, index_cols, year, month, total_label="TTL (K.€)", index_names=None, sort_by_current_act=False, add_ex_rate=False):
    if df_sub.empty: return pd.DataFrame(), "", ""
    df_sub = df_sub.copy()
    for c in index_cols:
        df_sub[c] = df_sub[c].fillna('').astype(str).str.strip().replace({'nan': '', 'NaT': '', 'None': ''})
 
    fcs = get_fc_cols(year, month)
    prev_year, prev_month, col_prev, phases = phase_labels(year, month)
    phase_curr = phases[0]
 
    def get_pivot(d): return d.pivot_table(index=index_cols, columns='Desc.', values='Rev. (€)', aggfunc='sum').fillna(0) if not d.empty else pd.DataFrame()
    s_prev = df_sub[(df_sub['Year'] == prev_year) & (df_sub['Month'] == prev_month) & (df_sub['Desc.'] == 'ACT')].groupby(index_cols)['Rev. (€)'].sum()
    p_curr = get_pivot(df_sub[(df_sub['Year'] == year) & (df_sub['Month'] == month)])
    p_ytd = get_pivot(df_sub[(df_sub['Year'] == year) & (df_sub['Month'] <= month)])
    p_ttl = get_pivot(df_sub[(df_sub['Year'] == year)])
 
    all_indices = set()
    for p in [s_prev, p_curr, p_ytd, p_ttl]:
        if not p.empty:
            if isinstance(p.index, pd.MultiIndex):
                all_indices.update([clean_idx_tuple(x) for x in p.index.tolist()])
            else:
                all_indices.update([clean_idx_tuple((x,)) for x in p.index.tolist()])
    if not all_indices: return pd.DataFrame(), col_prev, phase_curr
 
    all_indices = sorted(list(all_indices), key=lambda x: tuple(str(i) for i in x))
    current_index_names = index_names if index_names else (['CPS'] if index_cols == ['CPS'] else index_cols)
    idx = pd.MultiIndex.from_tuples(all_indices, names=current_index_names) if len(index_cols) > 1 else pd.Index([x[0] for x in all_indices], name=current_index_names[0])
 
    combined_dict = {(col_prev, 'ACT'): s_prev.reindex(idx).fillna(0) if not s_prev.empty else pd.Series(0.0, index=idx)}
    for phase_name, data in zip(phases, [p_curr, p_ytd, p_ttl]):
        for c in value_cols(fcs):
            combined_dict[(phase_name, c)] = data[c].reindex(idx).fillna(0) if not data.empty and c in data.columns else pd.Series(0.0, index=idx)
    fill_achi(combined_dict, phases, fcs)
 
    cols = ordered_cols(col_prev, phases, fcs)
    final_df = pd.DataFrame({k: combined_dict[k] for k in cols})
    final_df.columns = pd.MultiIndex.from_tuples(cols)
    final_df.index.names = current_index_names
 
    val_cols = [c for c in final_df.columns if c[1] in value_cols(fcs)]
    final_df = final_df.loc[final_df[val_cols].abs().sum(axis=1) >= 0.01]
 
    if sort_by_current_act and (phase_curr, 'ACT') in final_df.columns: final_df = final_df.sort_values(by=(phase_curr, 'ACT'), ascending=False)
 
    if 'BIZ Type' in final_df.index.names:
        cats = pd.CategoricalDtype(categories=['DIRECT', 'COMM', 'Unknown'], ordered=True)
        try:
            final_df.index = final_df.index.set_levels(final_df.index.levels[0].astype(cats), level=0)
            final_df = final_df.sort_index(level=0)
        except: pass
 
    total_row = fill_achi(final_df.sum(numeric_only=True), phases, fcs)
    if isinstance(final_df.index, pd.MultiIndex):
        total_idx = tuple([total_label] + [''] * (len(final_df.index.names)-1))
        t_df = pd.DataFrame([total_row], index=pd.MultiIndex.from_tuples([total_idx], names=final_df.index.names))
    else:
        t_df = pd.DataFrame([total_row], index=pd.Index([total_label], name=final_df.index.name))
 
    dfs_to_concat = [final_df, t_df]
    if add_ex_rate:
        dfs_to_concat += build_ex_rate_rows(df_sub, year, month, phases, fcs, total_row, final_df.index.names, pad='')
    return pd.concat(dfs_to_concat), col_prev, phase_curr
 
def get_biz_type_detailed_report(df, year, month):
    df = df.copy()
    for c in ['BIZ Type', 'KOx']:
        df[c] = df[c].fillna('').astype(str).str.strip().replace({'nan': '', 'NaT': '', 'None': ''})
 
    fcs = get_fc_cols(year, month)
    prev_year, prev_month, prev_phase_name, phase_names = phase_labels(year, month)
    cols = ordered_cols(prev_phase_name, phase_names, fcs)
 
    results = []
    biz_categories = ['DIRECT', 'COMM', 'Unknown']
    for biz in biz_categories:
        biz_df = df[(df['BIZ Type'] == biz) & (df['Year'] == year)]
        p_prev_df = df[(df['BIZ Type'] == biz) & (df['Year'] == prev_year) & (df['Month'] == prev_month)]
        if biz_df.empty and p_prev_df.empty: continue
 
        def piv(d): return d.pivot_table(index=['BIZ Type', 'KOx'], columns='Desc.', values='Rev. (€)', aggfunc='sum').fillna(0) if not d.empty else pd.DataFrame()
        p_m, p_y, p_fy, p_prev = piv(biz_df[biz_df['Month'] == month]), piv(biz_df[biz_df['Month'] <= month]), piv(biz_df), piv(p_prev_df)
 
        all_idx = set()
        for p in [p_m, p_y, p_fy, p_prev]:
            if not p.empty:
                p.index = pd.MultiIndex.from_tuples([clean_idx_tuple(x) for x in p.index.tolist()], names=['BIZ Type', 'KOx'])
                all_idx.update(p.index.tolist())
        if not all_idx: continue
 
        idx = pd.MultiIndex.from_tuples(sorted(list(all_idx), key=lambda x: tuple(str(i) for i in x)), names=['BIZ Type', 'KOx'])
        p_m, p_y, p_fy, p_prev = [p.reindex(idx, fill_value=0) for p in (p_m, p_y, p_fy, p_prev)]
 
        combined_dict = {(prev_phase_name, 'ACT'): p_prev.get('ACT', pd.Series(0.0, index=idx))}
        for phase_name, data in [(phase_names[0], p_m), (phase_names[1], p_y), (phase_names[2], p_fy)]:
            for c in value_cols(fcs):
                combined_dict[(phase_name, c)] = data.get(c, pd.Series(0.0, index=idx))
        fill_achi(combined_dict, phase_names, fcs)
 
        combined = pd.DataFrame({k: combined_dict[k] for k in cols}, index=idx)
        combined = combined[current_nonzero_mask(combined, phase_names[0], fcs)]
        if combined.empty: continue
        combined = combined.sort_values(by=(phase_names[0], 'ACT'), ascending=False)
 
        subtotal = fill_achi(combined.sum(numeric_only=True), phase_names, fcs)
        results.append(combined)
        results.append(pd.DataFrame([subtotal], index=pd.MultiIndex.from_tuples([(biz, f'{biz}_Subtotal_숨김')], names=['BIZ Type', 'KOx'])))
 
    if not results: return pd.DataFrame(), phase_names[0]
 
    final_df = pd.concat(results)
    grand_total = final_df[~final_df.index.get_level_values(1).str.contains('Subtotal_숨김', na=False)].sum(numeric_only=True)
    fill_achi(grand_total, phase_names, fcs)
    grand_row = pd.DataFrame([grand_total], index=pd.MultiIndex.from_tuples([('TTL (K.€)', ' ')], names=['BIZ Type', 'KOx']))
 
    valid_biz_df = df[df['BIZ Type'].isin(biz_categories)]
    ex_rows = build_ex_rate_rows(valid_biz_df, year, month, phase_names, fcs, grand_total, ['BIZ Type', 'KOx'])
    return pd.concat([final_df, grand_row] + ex_rows), phase_names[0]
 
def get_core_biz_summary_report(df, year, month):
    fcs = get_fc_cols(year, month)
    prev_year, prev_month, prev_phase_name, phase_names = phase_labels(year, month)
    cols = ordered_cols(prev_phase_name, phase_names, fcs)
 
    df_core = df[df['Business Type'].str.contains("Core", case=False, na=False)].copy()
    if df_core.empty: return pd.DataFrame(), phase_names[0]
 
    df_core['Cust. GR'] = df_core['Group 1'].replace({'HYU': 'HKMC', 'KIA': 'HKMC', 'GM': 'GM'})
    for c in ['Cust. GR', 'KOx']:
        df_core[c] = df_core[c].fillna('').astype(str).str.strip().replace({'nan': '', 'NaT': '', 'None': ''})
 
    results = []
    unique_grs = [g for g in ['HKMC', 'GM'] if g in df_core['Cust. GR'].values]
    unique_grs += [g for g in df_core['Cust. GR'].dropna().unique() if g not in ['HKMC', 'GM'] and g != '']
 
    for gr in unique_grs:
        gr_df = df_core[df_core['Cust. GR'] == gr]
        def piv(d): return d.pivot_table(index=['Cust. GR', 'KOx'], columns='Desc.', values='Rev. (€)', aggfunc='sum').fillna(0)
        p_m = piv(gr_df[(gr_df['Year'] == year) & (gr_df['Month'] == month)])
        p_y = piv(gr_df[(gr_df['Year'] == year) & (gr_df['Month'] <= month)])
        p_fy = piv(gr_df[gr_df['Year'] == year])
        p_prev = piv(gr_df[(gr_df['Year'] == prev_year) & (gr_df['Month'] == prev_month)])
 
        all_idx = set()
        for p in [p_m, p_y, p_fy, p_prev]:
            if not p.empty:
                p.index = pd.MultiIndex.from_tuples([clean_idx_tuple(x) for x in p.index.tolist()], names=['Cust. GR', 'KOx'])
                all_idx.update(p.index.tolist())
        if not all_idx: continue
 
        order_map = {'KOASIA': 1, 'KOKOR': 2, 'KOIN': 3, 'KOA': 4}
        idx_list = sorted(list(all_idx), key=lambda x: (order_map.get(str(x[1]), 99), str(x[1])))
        idx = pd.MultiIndex.from_tuples(idx_list, names=['Cust. GR', 'KOx'])
 
        combined_dict = {(prev_phase_name, 'ACT'): p_prev.reindex(idx, fill_value=0).get('ACT', pd.Series(0.0, index=idx))}
        for phase_name, data in [(phase_names[0], p_m), (phase_names[1], p_y), (phase_names[2], p_fy)]:
            data = data.reindex(idx, fill_value=0)
            for c in value_cols(fcs): combined_dict[(phase_name, c)] = data.get(c, pd.Series(0.0, index=idx))
        fill_achi(combined_dict, phase_names, fcs)
 
        combined = pd.DataFrame({k: combined_dict[k] for k in cols}, index=idx)
        combined = combined[current_nonzero_mask(combined, phase_names[0], fcs)]
        if combined.empty: continue
 
        subtotal = fill_achi(combined.sum(numeric_only=True), phase_names, fcs)
        results.append(combined)
        subtotal_idx_name = 'HYU_소계' if gr == 'HKMC' else 'GM_소계'
        results.append(pd.DataFrame([subtotal], index=pd.MultiIndex.from_tuples([('', subtotal_idx_name)], names=['Cust. GR', 'KOx'])))
 
    if not results: return pd.DataFrame(), phase_names[0]
 
    final_df = pd.concat(results)
    grand_total = final_df[final_df.index.get_level_values(1).str.contains('소계', na=False)].sum(numeric_only=True)
    fill_achi(grand_total, phase_names, fcs)
    grand_row = pd.DataFrame([grand_total], index=pd.MultiIndex.from_tuples([('Core Biz Rev. TTL (K.€)', ' ')], names=['Cust. GR', 'KOx']))
 
    ex_rows = build_ex_rate_rows(df_core, year, month, phase_names, fcs, grand_total, ['Cust. GR', 'KOx'])
    return pd.concat([final_df, grand_row] + ex_rows), phase_names[0]
 
def get_biz_report(df, biz_type, year, month):
    df = df.copy()
    for c in ['Project', 'Con.', 'SOP', 'Group 1', 'Group 2']:
        if c in df.columns:
            df[c] = df[c].fillna('').astype(str).str.strip().replace({'nan': '', 'NaT': '', 'None': ''})
    df['Project'] = df['Project'].replace({'': 'Unknown'})
 
    fcs = get_fc_cols(year, month)
    prev_year, prev_month, prev_phase_name, phase_names = phase_labels(year, month)
    cols = ordered_cols(prev_phase_name, phase_names, fcs)
    idx_names = ['Cust. GR', 'Project', 'Con.', 'SOP']
 
    biz_mask = df['Business Type'].str.contains(biz_type, case=False, na=False)
    df_biz = df[biz_mask & (df['Year'] == year)].copy()
    brands = ['HYU', 'KIA'] if biz_type == 'Power' else ['HYU', 'KIA', 'GM']
 
    results = []
    for brand in brands:
        if brand == 'GM':
            gm_mask = lambda d: (d['Project'] == 'GM') | (d['Group 1'] == 'GM') | (d['Group 2'] == 'GM')
            brand_df = df_biz[gm_mask(df_biz)]
            prev_mask = biz_mask & (df['Year'] == prev_year) & (df['Month'] == prev_month) & gm_mask(df)
            sd = {(prev_phase_name, 'ACT'): df[prev_mask & (df['Desc.'] == 'ACT')]['Rev. (€)'].sum()}
            for p_name, d in [(phase_names[0], brand_df[brand_df['Month'] == month]),
                              (phase_names[1], brand_df[brand_df['Month'] <= month]),
                              (phase_names[2], brand_df)]:
                for c in value_cols(fcs): sd[(p_name, c)] = d[d['Desc.'] == c]['Rev. (€)'].sum()
            fill_achi(sd, phase_names, fcs)
            subtotal = pd.Series({k: sd[k] for k in cols})
            results.append(pd.DataFrame([subtotal], index=pd.MultiIndex.from_tuples([(brand, f'{brand}_소계', '', '')], names=idx_names)))
            continue
 
        brand_df = df_biz[df_biz['Group 2'] == brand].copy()
        prev_mask = biz_mask & (df['Year'] == prev_year) & (df['Month'] == prev_month) & (df['Group 2'] == brand)
        df_prev_brand = df[prev_mask].copy()
        if brand_df.empty and df_prev_brand.empty: continue
 
        def piv(d): return d.pivot_table(index=['Project', 'Con.', 'SOP'], columns='Desc.', values='Rev. (€)', aggfunc='sum').fillna(0) if not d.empty else pd.DataFrame()
        p_m, p_y, p_fy, p_prev = piv(brand_df[brand_df['Month'] == month]), piv(brand_df[brand_df['Month'] <= month]), piv(brand_df), piv(df_prev_brand)
 
        all_idx = set()
        for p in [p_prev, p_m, p_y, p_fy]:
            if not p.empty:
                p.index = pd.MultiIndex.from_tuples([clean_idx_tuple(x) for x in p.index.tolist()], names=['Project', 'Con.', 'SOP'])
                all_idx.update(p.index.tolist())
        if not all_idx: continue
 
        idx = pd.MultiIndex.from_tuples(sorted(list(all_idx), key=lambda x: tuple(str(i) for i in x)), names=['Project', 'Con.', 'SOP'])
        p_prev, p_m, p_y, p_fy = [p.reindex(idx, fill_value=0) for p in (p_prev, p_m, p_y, p_fy)]
 
        combined_dict = {(prev_phase_name, 'ACT'): p_prev['ACT'] if 'ACT' in p_prev.columns else pd.Series(0.0, index=idx)}
        for phase_name, data in [(phase_names[0], p_m), (phase_names[1], p_y), (phase_names[2], p_fy)]:
            for c in value_cols(fcs):
                combined_dict[(phase_name, c)] = data[c] if c in data.columns else pd.Series(0.0, index=idx)
        fill_achi(combined_dict, phase_names, fcs)
        combined = pd.DataFrame({k: combined_dict[k] for k in cols}, index=idx)
 
        # Core Biz HYU/KIA: 당월 ACT가 OTHERS_THRESHOLD 미만인 항목은 Others로 합산
        if "Core" in biz_type and brand in ['HYU', 'KIA']:
            curr_act = combined[(phase_names[0], 'ACT')]
            is_explicit_others = pd.Series([str(x[0]).strip().lower() == 'others' for x in combined.index], index=combined.index)
            top_mask = (curr_act >= OTHERS_THRESHOLD) & (~is_explicit_others)
            main_df = combined[top_mask].copy()
            oth_source_df = combined[~top_mask].copy()
            if not main_df.empty:
                main_df = main_df.sort_values(by=(phase_names[0], 'ACT'), ascending=False)
            combined = main_df
            if not oth_source_df.empty:
                oth_sum = fill_achi(oth_source_df.sum(numeric_only=True), phase_names, fcs)
                val_cols = [c for c in combined.columns if c[1] in value_cols(fcs)]
                if oth_sum[val_cols].abs().sum() >= 0.01:
                    oth_row = pd.DataFrame([oth_sum], index=pd.MultiIndex.from_tuples([('Others', '', '')], names=['Project', 'Con.', 'SOP']))
                    combined = pd.concat([main_df, oth_row])
        else:
            combined = combined[current_nonzero_mask(combined, phase_names[0], fcs)]
            if not combined.empty:
                combined = combined.sort_values(by=(phase_names[0], 'ACT'), ascending=False)
 
        if combined.empty: continue
 
        subtotal = fill_achi(combined.sum(numeric_only=True), phase_names, fcs)
        combined.index = pd.MultiIndex.from_tuples([(brand, p, c, s) for p, c, s in combined.index], names=idx_names)
        results.append(combined)
        results.append(pd.DataFrame([subtotal], index=pd.MultiIndex.from_tuples([(brand, f'{brand}_소계', '', '')], names=idx_names)))
 
    if not results: return pd.DataFrame(), phase_names
    final_df = pd.concat(results)
 
    grand_total = final_df[final_df.index.get_level_values(1).str.contains('소계', na=False)].sum(numeric_only=True)
    fill_achi(grand_total, phase_names, fcs)
    grand_label = f'{BIZ_CONFIG.get(biz_type, biz_type)} Rev. TTL (K.€)'
    grand_row = pd.DataFrame([grand_total], index=pd.MultiIndex.from_tuples([(f'GRAND_TOTAL_MERGE_START{grand_label}', 'GRAND_TOTAL_MERGE_DEL', 'GRAND_TOTAL_MERGE_DEL', 'GRAND_TOTAL_MERGE_DEL')], names=idx_names))
    return pd.concat([final_df, grand_row]), phase_names
 
def get_others_detail_report(df, biz_type, year, month):
    """[추가] Sales Revenue 표에서 HYU/KIA별 'Others'로 합쳐져 보이지 않던 프로젝트 상세.
    get_biz_report와 같은 기준(당월 ACT < OTHERS_THRESHOLD, 또는 프로젝트명이 'Others')으로 골라
    같은 열 구성(전월 ACT / 당월 / YTD / 연간)으로 보여 줌. 브랜드 소계 = 본 표의 Others 행."""
    df = df.copy()
    for c in ['Project', 'Con.', 'SOP', 'Group 1', 'Group 2']:
        if c in df.columns:
            df[c] = df[c].fillna('').astype(str).str.strip().replace({'nan': '', 'NaT': '', 'None': ''})
    df['Project'] = df['Project'].replace({'': 'Unknown'})
 
    fcs = get_fc_cols(year, month)
    prev_year, prev_month, prev_phase_name, phase_names = phase_labels(year, month)
    cols = ordered_cols(prev_phase_name, phase_names, fcs)
    idx_names = ['Cust. GR', 'Project', 'Con.', 'SOP']
    biz_mask = df['Business Type'].str.contains(biz_type, case=False, na=False)
    df_biz = df[biz_mask & (df['Year'] == year)].copy()
 
    results = []
    for brand in ['HYU', 'KIA']:
        brand_df = df_biz[df_biz['Group 2'] == brand].copy()
        df_prev_brand = df[biz_mask & (df['Year'] == prev_year) & (df['Month'] == prev_month) & (df['Group 2'] == brand)].copy()
        if brand_df.empty and df_prev_brand.empty: continue
 
        def piv(d): return d.pivot_table(index=['Project', 'Con.', 'SOP'], columns='Desc.', values='Rev. (€)', aggfunc='sum').fillna(0) if not d.empty else pd.DataFrame()
        p_m, p_y, p_fy, p_prev = piv(brand_df[brand_df['Month'] == month]), piv(brand_df[brand_df['Month'] <= month]), piv(brand_df), piv(df_prev_brand)
        all_idx = set()
        for p in [p_prev, p_m, p_y, p_fy]:
            if not p.empty:
                p.index = pd.MultiIndex.from_tuples([clean_idx_tuple(x) for x in p.index.tolist()], names=['Project', 'Con.', 'SOP'])
                all_idx.update(p.index.tolist())
        if not all_idx: continue
        idx = pd.MultiIndex.from_tuples(sorted(list(all_idx), key=lambda x: tuple(str(i) for i in x)), names=['Project', 'Con.', 'SOP'])
        p_prev, p_m, p_y, p_fy = [p.reindex(idx, fill_value=0) for p in (p_prev, p_m, p_y, p_fy)]
 
        combined_dict = {(prev_phase_name, 'ACT'): p_prev['ACT'] if 'ACT' in p_prev.columns else pd.Series(0.0, index=idx)}
        for phase_name, data in [(phase_names[0], p_m), (phase_names[1], p_y), (phase_names[2], p_fy)]:
            for c in value_cols(fcs):
                combined_dict[(phase_name, c)] = data[c] if c in data.columns else pd.Series(0.0, index=idx)
        fill_achi(combined_dict, phase_names, fcs)
        combined = pd.DataFrame({k: combined_dict[k] for k in cols}, index=idx)
 
        is_explicit_others = pd.Series([str(x[0]).strip().lower() == 'others' for x in combined.index], index=combined.index)
        if "Core" in biz_type:
            oth_mask = (combined[(phase_names[0], 'ACT')] < OTHERS_THRESHOLD) | is_explicit_others   # get_biz_report와 동일 기준
        else:
            oth_mask = is_explicit_others   # PE 표는 금액 기준 합산을 하지 않음 → 데이터상 'Others' 프로젝트만 해당
        oth = combined[oth_mask]
        val_cols = [c for c in oth.columns if c[1] in value_cols(fcs)]
        oth = oth[oth[val_cols].abs().sum(axis=1) >= 0.01]
        if oth.empty: continue
        oth = oth.sort_values(by=[(phase_names[0], 'ACT'), (phase_names[1], 'ACT')], ascending=False)
 
        subtotal = fill_achi(oth.sum(numeric_only=True), phase_names, fcs)
        oth.index = pd.MultiIndex.from_tuples([(brand, p, c, s) for p, c, s in oth.index], names=idx_names)
        results.append(oth)
        results.append(pd.DataFrame([subtotal], index=pd.MultiIndex.from_tuples([(brand, f'{brand}_소계', '', '')], names=idx_names)))
 
    if not results: return pd.DataFrame(), phase_names
    final_df = pd.concat(results)
    grand_total = final_df[final_df.index.get_level_values(1).str.contains('소계', na=False)].sum(numeric_only=True)
    fill_achi(grand_total, phase_names, fcs)
    grand_label = f'{BIZ_CONFIG.get(biz_type, biz_type)} Others TTL (K.€)'
    grand_row = pd.DataFrame([grand_total], index=pd.MultiIndex.from_tuples([(f'GRAND_TOTAL_MERGE_START{grand_label}', 'GRAND_TOTAL_MERGE_DEL', 'GRAND_TOTAL_MERGE_DEL', 'GRAND_TOTAL_MERGE_DEL')], names=idx_names))
    return pd.concat([final_df, grand_row]), phase_names
 
TREND_GROUP_COL = 'Group 2'   # Sales Revenue Trend 집계 기준 (기존 CPS → Group 2)
 
def build_trend_report(df, end_year, end_month, group_col=TREND_GROUP_COL):
    months, curr_y, curr_m = [], end_year, end_month
    for _ in range(12):
        months.append((curr_y, curr_m))
        curr_m -= 1
        if curr_m == 0: curr_m, curr_y = 12, curr_y - 1
    months.reverse()
 
    df_act = df[df['Desc.'] == 'ACT'].copy()
    df_act[group_col] = df_act[group_col].fillna('').astype(str).str.strip().replace({'': '(미지정)', 'nan': '(미지정)', 'None': '(미지정)'})
    grp_list = sorted(df_act[group_col].unique().tolist())
 
    pivot_data = {}
    for y, m in months:
        col_name = f"{MONTH_NAMES[m]}.{str(y)[-2:]}"
        temp_df = df_act[(df_act['Year'] == y) & (df_act['Month'] == m)]
        pivot_data[col_name] = temp_df.groupby(group_col)['Rev. (€)'].sum()
 
    trend_df = pd.DataFrame(pivot_data).reindex(grp_list).fillna(0)
    trend_df = trend_df.loc[(trend_df.sum(axis=1) != 0)]
    trend_df.loc['TTL (K.€)'] = trend_df.sum(numeric_only=True)
    trend_df.columns.name = None
    trend_df.index.name = group_col
    trend_df.columns = [col.strip() for col in trend_df.columns.values]
    return trend_df
 
def render_html_view(df, phase_curr, apply_color=False, is_biz=False):
    table_id = f"table_{uuid.uuid4().hex[:8]}"
    df_display = df.replace(0, '')
    format_dict = {col: (format_percentage_html_no_trend if 'TTL' in str(col[0]) else format_percentage_html) if 'ACHI' in str(col[1]) else format_k_val for col in df.columns}
    table_class = 'class="report-table biz-table"' if is_biz else 'class="report-table"'
    styler = df_display.style.format(format_dict, na_rep='').set_table_attributes(table_class)
    if not is_biz: styler.set_table_styles([{'selector': 'th, td', 'props': [('border-collapse', 'separate')]}, {'selector': 'tr', 'props': [('display', 'table-row')]}])
    styler.set_properties(subset=get_numeric_cols(df), **{'text-align': 'right'})
    styler = apply_common_styles(styler, apply_hkmc_color=apply_color)
    html_str = post_process_html_styles(optimize_html_headers(styler.to_html(), df))
    return U(f'{get_dynamic_highlight_css(table_id, df, phase_curr)}<div id="{table_id}" class="table-container">{html_str}</div>')
 
def render_biz_html_table(df, phase_curr, apply_color=False):
    return render_html_view(df, phase_curr, apply_color=apply_color, is_biz=True)
 
def render_trend_html_table(df, apply_color=False):
    table_id = f"table_{uuid.uuid4().hex[:8]}"
    # 인덱스 이름(Group 2)을 월 머리글과 같은 줄에 두어 머리글이 두 줄로 끊겨 보이지 않게 함
    df = df.copy()
    grp_label = df.index.name
    df.index.name = None
    df.columns.name = grp_label
    styler = df.replace(0, '').style.format({col: format_k_val for col in df.columns}, na_rep='').set_table_attributes('class="report-table trend-table"')
    styler.set_properties(**{'text-align': 'right'})
    html_str = post_process_html_styles(apply_common_styles(styler, apply_hkmc_color=apply_color).to_html())
    return U(f'{get_trend_highlight_css(table_id)}<div id="{table_id}" class="table-container">{html_str}</div>')
 
def build_fc_vs_act_chart(raw_df, year, month):
    """당월 CPS별 FC vs ACT 차트. 1~7월: FC1 vs ACT / 8~12월: FC1·FC3 vs ACT"""
    fcs = get_fc_cols(year, month)
    df_c = raw_df[(raw_df['Year'] == year) & (raw_df['Month'] == month) & (raw_df['Desc.'].isin(value_cols(fcs)))]
    if df_c.empty: return None
 
    cps_pivot = df_c.pivot_table(index='CPS', columns='Desc.', values='Rev. (€)', aggfunc='sum').fillna(0).reset_index()
    proj_pivot = df_c.pivot_table(index=['CPS', 'Project'], columns='Desc.', values='Rev. (€)', aggfunc='sum').fillna(0).reset_index()
    for c in value_cols(fcs):
        if c not in cps_pivot.columns: cps_pivot[c] = 0.0
        if c not in proj_pivot.columns: proj_pivot[c] = 0.0
 
    def diff_html(act_k, fc_k, name):
        diff = act_k - fc_k
        pct = f"{diff / fc_k * 100:+.1f}%" if fc_k != 0 else ("+100.0%" if act_k > 0 else "N/A")
        color = 'darkred' if diff < 0 else 'darkblue'
        return f"<span style='color: {color};'>vs {name} {diff:+,.0f} K.€ ({pct})</span>"
 
    hover = {c: [] for c in value_cols(fcs)}
    for cps in cps_pivot['CPS']:
        cps_data = proj_pivot[proj_pivot['CPS'] == cps]
        for fc in fcs:
            top = cps_data.sort_values(by=fc, ascending=False).head(5)
            if top[fc].sum() != 0:
                lines = [f"<br><b>[Top 5 Projects ({fc_short(fc)} Target)]</b>"]
                lines += [f"{i}. {r['Project']} : {r[fc] / SCALE:,.0f} K.€" for i, (_, r) in enumerate(top.iterrows(), 1)]
                hover[fc].append("<br>".join(lines))
            else:
                hover[fc].append(f"<br><b>[No {fc_short(fc)} Data]</b>")
        top = cps_data.sort_values(by='ACT', ascending=False).head(5)
        if top['ACT'].sum() != 0:
            lines = ["<br><b>[Top 5 Projects (ACT Actual)]</b>"]
            for i, (_, r) in enumerate(top.iterrows(), 1):
                act_k = r['ACT'] / SCALE
                diffs = " | ".join(diff_html(act_k, r[fc] / SCALE, fc_short(fc)) for fc in fcs)
                lines.append(f"{i}. {r['Project']} : {act_k:,.0f} K.€ | {diffs}")
            hover['ACT'].append("<br>".join(lines))
        else:
            hover['ACT'].append("<br><b>[No ACT Data]</b>")
 
    colors = {fcs[0]: '#c7c7c7', 'ACT': '#1f77b4'}
    if len(fcs) > 1: colors[fcs[1]] = '#8ea9db'
    bars = []
    for c in value_cols(fcs):
        name = fc_short(c) if c != 'ACT' else 'ACT'
        y = cps_pivot[c] / SCALE
        bars.append(go.Bar(name=name, x=cps_pivot['CPS'], y=y, marker_color=colors[c],
                           text=y.apply(lambda x: f'{x:,.0f}'), textposition='inside',
                           textfont=dict(color='white', size=12, weight='bold'),
                           customdata=hover[c],
                           hovertemplate=f"<b>CPS: %{{x}}</b><br>{name}: %{{y:,.0f}} K.€%{{customdata}}<extra></extra>"))
    fig = go.Figure(data=bars)
    title_fc = ' & '.join(fc_short(f) for f in fcs)
    fig.update_layout(height=300, barmode='group', title=f'[{MONTH_NAMES.get(month)}] {title_fc} vs ACT by CPS (K.€)',
                      plot_bgcolor='rgba(0,0,0,0)', yaxis=dict(showgrid=True, gridcolor='#e6e6e6', visible=False),
                      margin=dict(l=20, r=20, t=50, b=20),
                      legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
    return unitize_fig(fig)
 
 
# ==========================================
# 5. 보고서 레이어: 요약 KPI / 자동 코멘트 / 엑셀·HTML 내보내기
# ==========================================
def build_kpi_summary(raw_df, year, month):
    """당월·YTD·연간의 ACT와 FC 대비 차이·달성률 (1~7월 FC1 / 8~12월 FC1·FC3)"""
    fcs = get_fc_cols(year, month)
    _, _, _, phases = phase_labels(year, month)
    d = raw_df[raw_df['Year'] == year]
    masks = {phases[0]: d['Month'] == month, phases[1]: d['Month'] <= month, phases[2]: d['Month'] > 0}
    rows = []
    for p, m in masks.items():
        sub = d[m]
        act = sub.loc[sub['Desc.'] == 'ACT', 'Rev. (€)'].sum()
        row = {'구간': p, 'ACT': act}
        for fc in fcs:
            v = sub.loc[sub['Desc.'] == fc, 'Rev. (€)'].sum()
            s = fc_short(fc)
            row[s] = v
            row[f'GAP vs {s}'] = act - v
            row[achi_col(fc)] = safe_ratio(act, v)
        rows.append(row)
    return pd.DataFrame(rows).set_index('구간')
 
def build_gap_table(raw_df, year, month, by, fc, ytd=False):
    d = raw_df[(raw_df['Year'] == year) & ((raw_df['Month'] <= month) if ytd else (raw_df['Month'] == month))]
    d = d[d['Desc.'].isin([fc, 'ACT'])]
    if d.empty: return pd.DataFrame(columns=[fc, 'ACT', 'GAP'])
    p = d.pivot_table(index=by, columns='Desc.', values='Rev. (€)', aggfunc='sum').fillna(0)
    for c in [fc, 'ACT']:
        if c not in p.columns: p[c] = 0.0
    p['GAP'] = p['ACT'] - p[fc]
    p = p[(p[fc].abs() + p['ACT'].abs()) > 0]
    return p.sort_values('GAP')
 
def _fmt_k(v): return f"{v / SCALE:+,.0f}K€"
 
def build_commentary(raw_df, year, month, top_n=3):
    """보고용 자동 코멘트. 각 비교 FC마다 전체 → CPS → 프로젝트 순으로 차이를 요약"""
    fcs = get_fc_cols(year, month)
    _, _, _, phases = phase_labels(year, month)
    kpi = build_kpi_summary(raw_df, year, month)
    lines = []
    for label, p in [('당월', phases[0]), ('YTD', phases[1])]:
        act = kpi.loc[p, 'ACT']
        parts = [f"{label} 매출 {act / SCALE:,.0f}K€"]
        for fc in fcs:
            s = fc_short(fc)
            parts.append(f"{s} 대비 {_fmt_k(kpi.loc[p, f'GAP vs {s}'])} (달성률 {kpi.loc[p, achi_col(fc)]:.0%})")
        lines.append(", ".join(parts))
 
    def top_items(g, positive):
        g = g[g['GAP'].abs() >= 0.5 * SCALE]   # 0.5K 미만 차이는 코멘트에서 제외
        g = g[g['GAP'] > 0].sort_values('GAP', ascending=False) if positive else g[g['GAP'] < 0].sort_values('GAP')
        return ", ".join(f"{i} {_fmt_k(r['GAP'])}" for i, r in g.head(top_n).iterrows()) or "없음"
 
    for fc in fcs:
        s = fc_short(fc)
        for by, by_label in [('CPS', 'CPS'), ('Project', '프로젝트')]:
            g = build_gap_table(raw_df, year, month, by, fc)
            if g.empty: continue
            lines.append(f"[당월 {s} 대비 · {by_label}] 초과: {top_items(g, True)} / 미달: {top_items(g, False)}")
    return lines
 
def render_kpi_tiles(kpi, year, month):
    fcs = get_fc_cols(year, month)
    for p in kpi.index[:2]:
        st.markdown(f"**{p}**")
        cols = st.columns(1 + len(fcs))
        cols[0].metric(U("ACT (K€)"), f"{kpi.loc[p, 'ACT'] / SCALE:,.0f}")
        for i, fc in enumerate(fcs, 1):
            s = fc_short(fc)
            cols[i].metric(f"{s} 대비 달성률", f"{kpi.loc[p, achi_col(fc)]:.0%}",
                           delta=U(f"{kpi.loc[p, f'GAP vs {s}'] / SCALE:+,.0f} K€"))
 
def kpi_to_display(kpi):
    out = kpi.copy()
    for c in out.columns:
        out[c] = out[c].map(lambda v: f"{v:.0%}") if 'ACHI' in c else out[c].map(lambda v: f"{v / SCALE:,.0f}")
    return out
 
def _export_label(v):
    s = str(v)
    s = s.replace('GRAND_TOTAL_MERGE_START', '').replace('GRAND_TOTAL_MERGE_DEL', '')
    s = re.sub(r'_Subtotal_숨김$', ' 소계', s)
    return U(s.replace('_소계', ' 소계'))
 
def to_excel_report(df_dict, kpi, commentary, year, month, notes=None):
    """보고용 엑셀: 1) Summary 시트(KPI+코멘트) 2) 각 리포트 시트
    - 숫자를 문자열이 아닌 숫자(K€)로 저장 → 엑셀에서 바로 합계·차트 가능
    - ACHI는 % 서식, 금액은 #,##0 서식, 머리글/인덱스 틀 고정"""
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        wb = writer.book
        f_title = wb.add_format({'bold': True, 'font_size': 14, 'font_color': '#002060'})
        f_sub = wb.add_format({'italic': True, 'font_color': '#595959'})
        f_hdr = wb.add_format({'bold': True, 'bg_color': '#002060', 'font_color': 'white', 'border': 1, 'align': 'center'})
        f_k = wb.add_format({'num_format': '#,##0', 'border': 1})
        f_pct = wb.add_format({'num_format': '0%', 'border': 1})
        f_idx = wb.add_format({'bold': True, 'border': 1, 'font_color': '#002060'})
        f_txt = wb.add_format({'text_wrap': True, 'valign': 'top'})
 
        ws = wb.add_worksheet('Summary')
        writer.sheets['Summary'] = ws
        fcs = get_fc_cols(year, month)
        ws.write(0, 0, f"매출 보고서 {year}.{month:02d}", f_title)
        ws.write(1, 0, U(f"비교 기준: {' · '.join(fcs)} 대비 ACT (1~7월: 전년 FC3·FC1 표시, 달성률 FC1 / 8~12월: FC1·FC3 표시, 달성률 FC3), 단위 K€"), f_sub)
        ws.write(3, 0, '구간', f_hdr)
        for j, c in enumerate(kpi.columns, 1): ws.write(3, j, c, f_hdr)
        for i, (p, r) in enumerate(kpi.iterrows(), 4):
            ws.write(i, 0, p, f_idx)
            for j, c in enumerate(kpi.columns, 1):
                ws.write_number(i, j, float(r[c]) if 'ACHI' in c else float(r[c]) / SCALE, f_pct if 'ACHI' in c else f_k)
        row0 = 4 + len(kpi) + 1
        ws.write(row0, 0, '주요 코멘트', f_title)
        for k, line in enumerate(commentary, row0 + 1):
            ws.merge_range(k, 0, k, 10, U(f"• {line}"), f_txt)
            ws.set_row(k, 30)
        ws.set_column(0, 0, 18); ws.set_column(1, len(kpi.columns), 14)
 
        for sheet_name, original_df in df_dict.items():
            df = original_df.copy()
            if isinstance(df.index, pd.MultiIndex):
                df.index = pd.MultiIndex.from_tuples([tuple(_export_label(x) for x in t) for t in df.index], names=df.index.names)
            else:
                df.index = pd.Index([_export_label(x) for x in df.index], name=df.index.name)
            pct_cols = [c for c in df.columns if 'ACHI' in str(c)]
            val_cols = [c for c in df.columns if c not in pct_cols]
            raw = sheet_name in RAW_VALUE_SHEETS      # PE/Core Sales Revenue 시트는 실제값(€)
            if raw:
                relabel = lambda x: str(x).replace(f'({UNIT})', f'({RAW_UNIT})')
                df.index = pd.MultiIndex.from_tuples([tuple(relabel(x) for x in t) for t in df.index], names=df.index.names) \
                    if isinstance(df.index, pd.MultiIndex) else pd.Index([relabel(x) for x in df.index], name=df.index.name)
            df[val_cols] = df[val_cols].apply(pd.to_numeric, errors='coerce') / (1.0 if raw else SCALE)
 
            styler = df.style
            styler = apply_common_styles(styler, apply_hkmc_color=True, is_export=True)
            if val_cols: styler = styler.set_properties(subset=val_cols, **{'number-format': '#,##0'})
            if pct_cols: styler = styler.set_properties(subset=pct_cols, **{'number-format': '0%'})
            # 머리글: 남색 배경 + ACT만 노란 글씨 (화면 표와 동일)
            hdr = lambda v: f"background-color: #002060; font-weight: bold; color: {'#FFFF00' if str(v) == 'ACT' else '#FFFFFF'};"
            styler = styler.map_index(hdr, axis=1) if hasattr(styler, 'map_index') else styler.applymap_index(hdr, axis=1)
            name = sheet_name[:31]
            styler.to_excel(writer, sheet_name=name)
            w = writer.sheets[name]
            w.set_column(0, df.index.nlevels - 1, 16)
            w.set_column(df.index.nlevels, df.index.nlevels + len(df.columns), 12)
            hdr_rows = df.columns.nlevels + (1 if any(n for n in df.index.names) else 0)
            w.freeze_panes(hdr_rows, df.index.nlevels)
            if raw:
                w.write(hdr_rows + len(df) + 1, 0, U("단위: € (실제값)"), f_sub)
            if notes and notes.get(sheet_name):
                r0 = hdr_rows + len(df) + 3
                w.write(r0, 0, "설명", f_title)
                for k, line in enumerate(comment_plain(notes[sheet_name]), r0 + 1):
                    w.write(k, 0, U(line))
    return output.getvalue()
 
 
 
# ==========================================
# 5-2. 동적 분석 기능: 필터 / 드릴다운 / 워터폴 / 누적 진도 / 인터랙티브 표
# ==========================================
FILTER_DEFS = [  # (컬럼, 사이드바 라벨)
    ('CPS', 'CPS'),
    ('Business Type', '사업유형 (PE/Core)'),
    ('BIZ Type', 'DIRECT / COMM'),
    ('Group 2', '고객 (HYU/KIA/GM…)'),
    ('KOx', '법인 (KOx)'),
]
 
def render_filters(raw_df):
    """사이드바 공통 필터. 아무것도 고르지 않으면 전체. 반환: (필터된 df, 적용된 필터 설명)"""
    st.sidebar.markdown("### 🔎 공통 필터")
    df, applied = raw_df, []
    for col, label in FILTER_DEFS:
        if col not in df.columns: continue
        opts = sorted([str(x) for x in raw_df[col].dropna().unique() if str(x).strip() != ''])
        sel = st.sidebar.multiselect(label, opts, key=f"flt_{col}", placeholder="전체")
        if sel:
            df = df[df[col].astype(str).isin(sel)]
            applied.append(f"{label.split(' (')[0]}: {', '.join(sel)}")
    if applied and st.sidebar.button("필터 초기화"):
        for col, _ in FILTER_DEFS: st.session_state.pop(f"flt_{col}", None)
        st.rerun()
    return df, applied
 
def _fc_act_pivot(df, year, month, by, fcs, ytd=False):
    d = df[(df['Year'] == year) & ((df['Month'] <= month) if ytd else (df['Month'] == month))]
    d = d[d['Desc.'].isin(value_cols(fcs))]
    if d.empty: return pd.DataFrame()
    p = d.pivot_table(index=by, columns='Desc.', values='Rev. (€)', aggfunc='sum').fillna(0)
    for c in value_cols(fcs):
        if c not in p.columns: p[c] = 0.0
    p = p[value_cols(fcs)]
    for fc in fcs:
        p[f'GAP vs {fc_short(fc)}'] = p['ACT'] - p[fc]
    for fc in achi_fcs(fcs):
        p[achi_col(fc)] = safe_ratio(p['ACT'], p[fc])
    return p[(p[value_cols(fcs)].abs().sum(axis=1)) > 0].sort_values('ACT', ascending=False)
 
def build_project_drill(df, year, month, cps, ytd=False, top_n=15):
    """선택 CPS의 프로젝트별 FC vs ACT (가로 막대) + 표"""
    fcs = get_fc_cols(year, month)
    p = _fc_act_pivot(df[df['CPS'].astype(str) == str(cps)], year, month, 'Project', fcs, ytd)
    if p.empty: return None, p
    show = p.head(top_n).iloc[::-1]
    colors = {fcs[0]: '#c7c7c7', 'ACT': '#1f77b4'}
    if len(fcs) > 1: colors[fcs[1]] = '#8ea9db'
    fig = go.Figure()
    for c in value_cols(fcs):
        name = 'ACT' if c == 'ACT' else fc_short(c)
        fig.add_bar(y=show.index.astype(str), x=show[c] / SCALE, name=name, orientation='h', marker_color=colors[c],
                    hovertemplate=f"%{{y}}<br>{name}: %{{x:,.0f}} K€<extra></extra>")
    scope = 'YTD' if ytd else MONTH_NAMES.get(month)
    fig.update_layout(barmode='group', height=max(300, 28 * len(show) * len(value_cols(fcs)) // 2 + 120),
                      title=f'[{cps} · {scope}] 프로젝트별 {" & ".join(fc_short(f) for f in fcs)} vs ACT (K€)',
                      plot_bgcolor='rgba(0,0,0,0)', margin=dict(l=20, r=20, t=50, b=20),
                      legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
    return unitize_fig(fig), p
 
def build_gap_waterfall(df, year, month, fc, by='CPS', ytd=False, top_n=8):
    """FC 합계 → 항목별 차이(GAP) → ACT 합계 워터폴. top_n 밖의 항목은 '기타'로 합산"""
    p = build_gap_table(df, year, month, by, fc, ytd=ytd)
    if p.empty: return None
    fc_total, act_total = p[fc].sum(), p['ACT'].sum()
    g = p['GAP'].reindex(p['GAP'].abs().sort_values(ascending=False).index)
    main, rest = g.head(top_n), g.iloc[top_n:]
    main = main.sort_values(ascending=False)
    labels = [f'{fc_short(fc)} 합계'] + [str(i) for i in main.index] + (['기타'] if len(rest) else []) + ['ACT 합계']
    vals = [fc_total] + list(main.values) + ([rest.sum()] if len(rest) else []) + [act_total]
    measure = ['absolute'] + ['relative'] * (len(vals) - 2) + ['total']
    fig = go.Figure(go.Waterfall(
        x=labels, y=[v / SCALE for v in vals], measure=measure,
        text=[f'{v / SCALE:,.0f}' if m != 'relative' else f'{v / SCALE:+,.0f}' for v, m in zip(vals, measure)],
        textposition='outside',
        increasing=dict(marker=dict(color='#2e7d32')), decreasing=dict(marker=dict(color='#c62828')),
        totals=dict(marker=dict(color='#002060')), connector=dict(line=dict(color='#bfbfbf'))))
    # 차이가 잘 보이도록 y축을 0이 아닌 누적 범위에 맞춰 확대
    levels = np.cumsum([fc_total] + list(vals[1:-1])) / SCALE
    lo, hi = min(levels.min(), act_total / SCALE), max(levels.max(), act_total / SCALE)
    if lo > 0:
        pad = max((hi - lo) * 0.6, hi * 0.02)
        fig.update_yaxes(range=[max(0, lo - pad), hi + pad])
    scope = f'YTD {MONTH_NAMES.get(month)}' if ytd else MONTH_NAMES.get(month)
    fig.update_layout(title=f'[{scope}] {fc_short(fc)} → ACT 차이 분해 ({by}별, K€)  |  달성률 {safe_ratio(act_total, fc_total):.0%}',
                      height=380, plot_bgcolor='rgba(0,0,0,0)', showlegend=False,
                      yaxis=dict(showgrid=True, gridcolor='#e6e6e6'), margin=dict(l=20, r=20, t=50, b=20))
    return unitize_fig(fig)
 
def build_cumulative_chart(df, year, month):
    """1~12월 누적: ACT(선택 월까지) vs FC1 누적 vs FC3 누적(8~12월 선택 시)"""
    fcs = get_fc_cols(year, month)
    d = df[df['Year'] == year]
    monthly = d[d['Desc.'].isin(value_cols(fcs))].pivot_table(index='Month', columns='Desc.', values='Rev. (€)', aggfunc='sum')
    monthly = monthly.reindex(range(1, 13)).fillna(0)
    for c in value_cols(fcs):
        if c not in monthly.columns: monthly[c] = 0.0
    cum = monthly.cumsum() / SCALE
    x = [MONTH_NAMES[m] for m in cum.index]
    fig = go.Figure()
    styles = {fcs[0]: dict(color='#7f7f7f', dash='dash')}
    if len(fcs) > 1: styles[fcs[1]] = dict(color='#8ea9db', dash='dot')
    for fc in fcs:
        fig.add_scatter(x=x, y=cum[fc], name=f'{fc_short(fc)} 누적', mode='lines', line=dict(width=2, **styles[fc]),
                        hovertemplate=f"%{{x}}<br>{fc_short(fc)} 누적: %{{y:,.0f}} K€<extra></extra>")
    act = cum['ACT'].where(cum.index <= month)
    fig.add_scatter(x=x, y=act, name='ACT 누적', mode='lines+markers', line=dict(color='#1f77b4', width=3),
                    hovertemplate="%{x}<br>ACT 누적: %{y:,.0f} K€<extra></extra>")
    fig.add_vline(x=month - 1, line=dict(color='#c00000', width=1, dash='dot'))
    if month >= FC3_START_MONTH:
        fig.add_vrect(x0=FC3_START_MONTH - 1.5, x1=11.5, fillcolor='#8ea9db', opacity=0.08, line_width=0,
                      annotation_text='FC3 구간', annotation_position='top left')
    fig.update_layout(title=f'{year} 누적 진도 (K€)', height=320, plot_bgcolor='rgba(0,0,0,0)',
                      yaxis=dict(showgrid=True, gridcolor='#e6e6e6'), margin=dict(l=20, r=20, t=50, b=20),
                      legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
    return unitize_fig(fig)
 
def to_interactive_frame(df):
    """리포트 표를 정렬·검색 가능한 평면 표(K€, %)로 변환"""
    out = df.copy()
    out.columns = [' | '.join(str(x) for x in c) if isinstance(c, tuple) else str(c) for c in out.columns]
    if isinstance(out.index, pd.MultiIndex):
        out.index = pd.MultiIndex.from_tuples([tuple(_export_label(x) for x in t) for t in out.index], names=out.index.names)
    else:
        out.index = pd.Index([_export_label(x) for x in out.index], name=out.index.name)
    out = out.reset_index()
    cfg = {}
    for c in out.columns:
        if 'ACHI' in c:
            out[c] = pd.to_numeric(out[c], errors='coerce') * 100
            cfg[c] = st.column_config.NumberColumn(c, format="%.0f%%")
        elif c not in (df.index.names or []) and pd.api.types.is_numeric_dtype(out[c]):
            out[c] = (out[c] / SCALE).round(0)
            cfg[c] = st.column_config.NumberColumn(c, format="localized")
    return out, cfg
 
 
# ==========================================
# 5-3. [추가] 월별 ACT·FC 콤보 차트 / Sales Revenue 설명란 / 엑셀 실제값 시트
# ==========================================
RAW_VALUE_SHEETS = {'PE_Biz_Detailed', 'Core_Biz_Detailed'}   # 엑셀에 K€가 아닌 실제값(€)으로 저장할 시트
 
def build_monthly_combo_chart(df, year, month):
    """1~12월 ACT vs 해당 월 기준 FC(1~7월 FC1, 8~12월 FC3) 막대 + 월 달성률 선"""
    from plotly.subplots import make_subplots
    yy = str(int(year))[-2:]
    d = df[df['Year'] == year]
    piv = d.pivot_table(index='Month', columns='Desc.', values='Rev. (€)', aggfunc='sum').reindex(range(1, 13)).fillna(0)
    for c in ['ACT', f'{yy} FC1', f'{yy} FC3']:
        if c not in piv.columns: piv[c] = 0.0
    months = list(range(1, 13))
    x = [MONTH_NAMES[m] for m in months]
    ref_vals, ref_names = [], []
    for m in months:
        use_fc3 = m >= FC3_START_MONTH and piv.loc[m, f'{yy} FC3'] != 0
        ref_vals.append(piv.loc[m, f'{yy} FC3'] if use_fc3 else piv.loc[m, f'{yy} FC1'])
        ref_names.append('FC3' if use_fc3 else 'FC1')
    ref = pd.Series(ref_vals, index=months) / SCALE
    act = (piv['ACT'] / SCALE).where(pd.Series(months, index=months) <= month)
    achi = [(act[m] / ref[m]) if (m <= month and ref[m] != 0) else None for m in months]
 
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    # FC는 한 막대로(월마다 기준 FC 색상), 범례는 FC1/FC3 각각 표시
    colors = ['#c7c7c7' if n == 'FC1' else '#8ea9db' for n in ref_names]
    fig.add_bar(x=x, y=ref, name='FC (기준)', marker_color=colors, showlegend=False,
                customdata=ref_names, hovertemplate="%{x} %{customdata}: %{y:,.0f} K€<extra></extra>")
    fig.add_scatter(x=[None], y=[None], mode='markers', marker=dict(symbol='square', size=12, color='#c7c7c7'), name='FC1 (1~7월 기준)')
    fig.add_scatter(x=[None], y=[None], mode='markers', marker=dict(symbol='square', size=12, color='#8ea9db'), name='FC3 (8~12월 기준)')
    fig.add_bar(x=x, y=act, name='ACT', marker_color='#002060',
                text=[f'{v:,.0f}' if pd.notna(v) else '' for v in act], textposition='outside', textfont=dict(size=10),
                hovertemplate="%{x} ACT: %{y:,.0f} K€<extra></extra>")
    fig.add_scatter(x=x, y=[a * 100 if a is not None else None for a in achi], name='달성률', mode='lines+markers+text',
                    line=dict(color='#c00000', width=2), marker=dict(size=7),
                    text=[f'{a:.0%}' if a is not None else '' for a in achi], textposition='top center',
                    textfont=dict(color='#c00000', size=10), hovertemplate="%{x} 달성률: %{y:.0f}%<extra></extra>",
                    secondary_y=True)
    fig.add_hline(y=100, line=dict(color='#c00000', width=1, dash='dot'), secondary_y=True)
    fig.update_layout(title=f'{year} 월별 ACT vs FC 및 달성률 (K€)', barmode='group', height=340,
                      plot_bgcolor='rgba(0,0,0,0)', margin=dict(l=20, r=20, t=50, b=60),
                      legend=dict(orientation="h", yanchor="top", y=-0.12, xanchor="center", x=0.5, font=dict(size=10)))
    # 막대는 아래쪽, 달성률 선은 위쪽에 오도록 두 축 범위를 나눔 (라벨 겹침 방지)
    bar_max = max([v for v in list(ref) + list(act.dropna()) if pd.notna(v)] + [1])
    pcts = [a * 100 for a in achi if a is not None] + [100]
    hi, lo = max(pcts), min(pcts); span = max(hi - lo, 20)
    fig.update_yaxes(showgrid=True, gridcolor='#e6e6e6', range=[0, bar_max * 1.75], secondary_y=False)
    fig.update_yaxes(showgrid=False, showticklabels=False, zeroline=False, range=[lo - 1.8 * span, hi + 0.35 * span], secondary_y=True)
    return unitize_fig(fig)
 
def _kc(v): return f"{v / SCALE:+,.0f}K.€"
 
def _biz_month_scope(df, biz_type, year, month):
    """Sales Revenue 표와 같은 범위 (PE: HYU/KIA, Core: HYU/KIA + GM)의 당월 데이터"""
    d = df[df['Business Type'].str.contains(biz_type, case=False, na=False) & (df['Year'] == year) & (df['Month'] == month)].copy()
    for c in ['Project', 'Group 1', 'Group 2', 'Item']:
        d[c] = d[c].fillna('').astype(str).str.strip()
    d['Project'] = d['Project'].replace({'': 'Unknown', 'nan': 'Unknown'})
    hk = d['Group 2'].isin(['HYU', 'KIA'])
    if biz_type == 'Power': return d[hk]
    gm = (d['Project'] == 'GM') | (d['Group 1'] == 'GM') | (d['Group 2'] == 'GM')
    return d[hk | gm]
 
def _project_gap(d, fc):
    d = d[d['Desc.'].isin([fc, 'ACT'])]
    if d.empty: return pd.DataFrame(columns=[fc, 'ACT', 'GAP'])
    p = d.pivot_table(index='Project', columns='Desc.', values='Rev. (€)', aggfunc='sum').fillna(0)
    for c in [fc, 'ACT']:
        if c not in p.columns: p[c] = 0.0
    p['GAP'] = p['ACT'] - p[fc]
    return p[(p[fc].abs() + p['ACT'].abs()) > 0]
 
def _pick_drivers(gaps, positive, share=0.8, max_n=5, min_abs=None):
    """달성률을 가장 잘 설명하는 상위 프로젝트: 해당 방향 합계의 share(80%)를 설명할 때까지, 최대 max_n개"""
    s = gaps[gaps > 0].sort_values(ascending=False) if positive else gaps[gaps < 0].sort_values()
    s = s[s.abs() >= (0.5 * SCALE if min_abs is None else min_abs)]
    out, cum, total = [], 0.0, s.sum()
    for k, v in s.items():
        out.append((k, v)); cum += v
        if len(out) >= max_n or abs(cum) >= abs(total) * share: break
    return out
 
def _line(k, v, fs): return f"{k}: {_kc(v)}, {fs}대비 매출 {'증가' if v > 0 else '감소'}"
 
def build_core_comment(df, year, month):
    fc = get_fc_cols(year, month)[-1]; fs = fc_short(fc)
    p = _project_gap(_biz_month_scope(df, 'Core', year, month), fc)
    if p.empty: return []
    act, fcv = p['ACT'].sum(), p[fc].sum()
    if fcv == 0: return [f"**Core Biz {MONTH_NAMES[month]}**: {fs} 값이 없어 달성률을 계산할 수 없습니다."]
    achi = safe_ratio(act, fcv); up = achi >= 1
    lines = [f"**Core Biz {MONTH_NAMES[month]} ACHI {achi:.0%}** ({fs}대비 {_kc(act - fcv)})"]
    lines += [_line(k, v, fs) for k, v in _pick_drivers(p['GAP'], up)]
    off = _pick_drivers(p['GAP'], not up, max_n=3)
    if off:
        lines.append(f"*{'증가분을 일부 상쇄한 감소' if up else '감소분을 일부 상쇄한 증가'}*")
        lines += [_line(k, v, fs) for k, v in off]
    return lines
 
PE_ITEM_GROUPS = [('ICCU1 & VCMS', ['ICCU1', 'VCMS'], True),   # True: 모든 프로젝트 설명
                  ('ICCU2', ['ICCU2'], False)]                 # False: 주요 기여 프로젝트만
 
def build_pe_comment(df, year, month):
    fc = get_fc_cols(year, month)[-1]; fs = fc_short(fc)
    d = _biz_month_scope(df, 'Power', year, month)
    d['Item'] = d['Item'].str.upper()
    lines = []
    for label, items, all_projects in PE_ITEM_GROUPS:
        g = d[d['Item'].isin(items)]
        p = _project_gap(g, fc)
        if p.empty: continue
        act, fcv = p['ACT'].sum(), p[fc].sum()
        achi = safe_ratio(act, fcv); up = achi >= 1
        achi_txt = f"{fs}대비 {achi:.0%}" if fcv != 0 else f"{fs} 없음"
        lines.append(f"**{label}** : {_kc(act - fcv)}, {achi_txt}")
        # 프로젝트별 당월 판매 수량 (ACT 기준, 아이템마다)
        qa = g[g['Desc.'] == 'ACT']
        pq = pd.to_numeric(qa["Q'ty"], errors='coerce').fillna(0).groupby([qa['Project'], qa['Item']]).sum()
        # 프로젝트·아이템별 FC 대비 차이 (ACT - FC)
        gi = g[g['Desc.'].isin([fc, 'ACT'])].pivot_table(index=['Project', 'Item'], columns='Desc.', values='Rev. (€)', aggfunc='sum').fillna(0)
        for c in [fc, 'ACT']:
            if c not in gi.columns: gi[c] = 0.0
        igap = gi['ACT'] - gi[fc]
        def pline(k, v):
            its = [it for it in items if (k, it) in igap.index or (k, it) in pq.index]
            q = " ".join(f"({i}) {it}: {pq.get((k, it), 0):,.0f}대 판매 ({_kc(igap.get((k, it), 0))})" for i, it in enumerate(its, 1))
            return f"{k}: {_kc(v)} {q}"
        if all_projects:
            s = p['GAP'].sort_values(ascending=not up)   # 달성: 증가 큰 순 / 미달: 감소 큰 순
            lines += [pline(k, v) for k, v in s.items()]
        else:
            lines += [pline(k, v) for k, v in _pick_drivers(p['GAP'], up)]
            off = _pick_drivers(p['GAP'], not up, max_n=3)
            if off:
                lines.append(f"*{'일부 상쇄(감소)' if up else '일부 상쇄(증가)'}*")
                lines += [pline(k, v) for k, v in off]
    return lines
 
def render_comment_box(lines):
    if not lines: return ""
    with st.container(border=True):
        lines = [U(l) for l in lines]
        st.markdown("📝 **설명**  \n" + "  \n".join(lines))
    body = "<br>".join(re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', re.sub(r'(?<!\*)\*([^*]+)\*(?!\*)', r'<i>\1</i>', l)) for l in lines)
    return f'<div style="border:1px solid #8ea9db; border-radius:6px; padding:8px 12px; margin:-6px 0 14px 0; font-size:12px; line-height:1.6;"><b>📝 설명</b><br>{body}</div>'
 
def comment_plain(lines): return [U(re.sub(r'\*+', '', l)) for l in lines]
 
# ==========================================
# 5-1. [추가] 연도별·월별 매출 분석 메뉴
#    - FC와 무관하게 실적(Desc. == 'ACT')만 집계. 기존 '매출 보고서' 함수·전역 변수와 분리되어 있음
#    - 증감률은 두 해 모두 실적이 있는 달끼리만 비교 (진행 중인 해를 전년 12개월과 비교하지 않음)
# ==========================================
MENU_FC, MENU_YM = "매출 보고서 (FC 대비)", "연도별·월별 매출 분석"
YM_DIMS = {'고객 (Group 2)': 'Group 2', 'PE / Core': 'Business Type', 'CPS': 'CPS', 'Item': 'Item',
           '법인 (KOx)': 'KOx', 'DIRECT / COMM': 'BIZ Type', '프로젝트': 'Project'}
YM_TIDY_DIMS = ['Business Type', 'BIZ Type', 'Group 1', 'Group 2', 'CPS', 'Project', 'Item', 'KOx']
YM_MEASURE_COLS = ['Rev. (€)', 'Rev. ($)', 'Rev. ₩', "Q'ty"]
YM_BLANK = '(미지정)'
YM_COL_PREV, YM_COL_CURR = '#8ea9db', '#002060'
 
def ym_month_label(months):
    """[1,2,3,5] -> '1-3, 5월'"""
    runs = []
    for m in sorted(months):
        if runs and m == runs[-1][1] + 1: runs[-1][1] = m
        else: runs.append([m, m])
    return ', '.join(f'{a}' if a == b else f'{a}-{b}' for a, b in runs) + '월' if runs else '없음'
 
def ym_growth(curr, prev):
    """증감률. 비교 대상이 없거나 0 이하이면 계산하지 않음"""
    return curr / prev - 1 if pd.notna(curr) and pd.notna(prev) and prev > 0 else np.nan
 
def ym_tidy(df):
    """업로드 데이터 → 실적(ACT)만 연·월·구분별 1행으로 정리한 표"""
    d = df[(df['Desc.'].str.upper() == 'ACT') & df['Month'].between(1, 12)].copy()
    for c in YM_TIDY_DIMS:
        d[c] = d[c].fillna('').astype(str).str.strip().replace({'': YM_BLANK, 'nan': YM_BLANK, 'None': YM_BLANK, 'Unknown': YM_BLANK})
    out = d.groupby(['Year', 'Month'] + YM_TIDY_DIMS, as_index=False)[YM_MEASURE_COLS].sum()
    out = out[(out[YM_MEASURE_COLS] != 0).any(axis=1)]
    out.insert(2, 'Quarter', ((out['Month'] - 1) // 3 + 1).map(lambda q: f'{q}Q'))
    return out.reset_index(drop=True)
 
def ym_coverage(tidy, col):
    """연도별 실적이 있는 월 목록 {2025: [1..12], 2026: [1..11]} (필터 적용 전 데이터로 판단)"""
    s = tidy[tidy[col] != 0]
    return {int(y): sorted(int(m) for m in g.unique()) for y, g in s.groupby('Year')['Month']}
 
def ym_sum(tidy, col, year, months):
    return float(tidy.loc[(tidy['Year'] == year) & tidy['Month'].isin(months), col].sum())
 
def ym_common(cov, year):
    return sorted(set(cov.get(year, [])) & set(cov.get(year - 1, [])))
 
def ym_yearly_table(tidy, col, cov):
    rows = {}
    for y, months in sorted(cov.items()):
        common = ym_common(cov, y)
        total = ym_sum(tidy, col, y, months)
        r = {'실적 월': ym_month_label(months), '매출액': total, '월평균': total / len(months)}
        for q in range(4):
            qm = [m for m in range(q * 3 + 1, q * 3 + 4) if m in months]
            r[f'{q + 1}Q'] = ym_sum(tidy, col, y, qm) if qm else np.nan
        curr, prev = (ym_sum(tidy, col, y, common), ym_sum(tidy, col, y - 1, common)) if common else (np.nan, np.nan)
        r.update({'비교 구간': ym_month_label(common) if common else '-', '전년 동기간': prev, '증감': curr - prev, '증감률': ym_growth(curr, prev)})
        rows[f'{y}년'] = r
    out = pd.DataFrame.from_dict(rows, orient='index')
    out.index.name = '연도'
    return out
 
def ym_monthly_table(tidy, col, cov, year):
    """기준 연도와 전년의 월별 비교표 (분기 소계, 연간 합계, 동기간 누계 포함)"""
    pm, cm = cov.get(year - 1, []), cov.get(year, [])
    common = ym_common(cov, year)
    p_name, c_name = f'{year - 1}년', f'{year}년'
    rows = {}
    def add(label, p, c, comparable):
        rows[label] = {p_name: p, c_name: c, '증감': c - p if comparable else np.nan, '증감률': ym_growth(c, p) if comparable else np.nan}
    def add_sum(label, months):
        ps, cs = [m for m in months if m in pm], [m for m in months if m in cm]
        add(label, ym_sum(tidy, col, year - 1, ps) if ps else np.nan, ym_sum(tidy, col, year, cs) if cs else np.nan, bool(ps) and ps == cs)
    for m in range(1, 13):
        add_sum(f'{m}월', [m])
        if m in common:
            upto = [k for k in common if k <= m]
            p, c = ym_sum(tidy, col, year - 1, upto), ym_sum(tidy, col, year, upto)
            rows[f'{m}월'].update({f'누계 {p_name}': p, f'누계 {c_name}': c, '누계 증감률': ym_growth(c, p)})
        if m % 3 == 0: add_sum(f'{m // 3}Q 소계', [m - 2, m - 1, m])
    add_sum('연간 합계', range(1, 13))
    if common and not (common == pm == cm): add_sum(f'동기간 합계 ({ym_month_label(common)})', common)
    out = pd.DataFrame.from_dict(rows, orient='index')
    for c in [f'누계 {p_name}', f'누계 {c_name}', '누계 증감률']:
        if c not in out.columns: out[c] = np.nan
    out.index.name = '월'
    return out
 
def ym_fold(tidy, dim, col, year, top_n):
    """구분 항목이 많으면 기준 연도 매출 상위 top_n개만 남기고 '기타'로 묶음"""
    s = tidy[tidy['Year'].isin([year, year - 1])].groupby(dim)[col].sum().abs().sort_values(ascending=False)
    if top_n is None or len(s) <= top_n: return tidy
    keep = set(s.index[:top_n])
    out = tidy.copy()
    out[dim] = out[dim].where(out[dim].isin(keep), '기타 (나머지 합계)')
    return out
 
def ym_group_order(piv, by):
    order = piv[by].fillna(0).sort_values(ascending=False).index.tolist()
    return [x for x in order if not str(x).startswith('기타 (')] + [x for x in order if str(x).startswith('기타 (')]
 
def ym_group_yearly(tidy, dim, col, cov, year):
    """구분별 연도 매출 + 기준 연도의 동기간 증감·구성비"""
    years, common = sorted(cov), ym_common(cov, year)
    piv = tidy.pivot_table(index=dim, columns='Year', values=col, aggfunc='sum').reindex(columns=years).fillna(0.0)
    piv.columns = [f'{y}년' for y in years]
    piv = piv.loc[ym_group_order(piv, f'{year}년')]
    total = piv[f'{year}년'].sum()
    piv[f'{year}년 구성비'] = piv[f'{year}년'] / total if total else np.nan
    if common:
        same = lambda y: tidy[(tidy['Year'] == y) & tidy['Month'].isin(common)].groupby(dim)[col].sum().reindex(piv.index).fillna(0.0)
        c, p = same(year), same(year - 1)
        piv['전년 동기간'], piv['증감'] = p, c - p
        piv['증감률'] = [ym_growth(a, b) for a, b in zip(c, p)]
    piv.loc['합계'] = piv.sum(numeric_only=True)
    if common: piv.loc['합계', '증감률'] = ym_growth(c.sum(), p.sum())
    piv.index.name = dim
    return piv
 
def ym_group_monthly(tidy, dim, col, cov, year):
    """구분 × 연도 행, 1-12월 열 (최근 2개년)"""
    years = [y for y in (year - 1, year) if y in cov]
    d = tidy[tidy['Year'].isin(years)]
    piv = d.pivot_table(index=[dim, 'Year'], columns='Month', values=col, aggfunc='sum')
    groups = ym_group_order(d.pivot_table(index=dim, columns='Year', values=col, aggfunc='sum').reindex(columns=years), year)
    piv = piv.reindex(pd.MultiIndex.from_product([groups, years]), columns=range(1, 13)).fillna(0.0)
    total = pd.concat({'합계': piv.groupby(level=1).sum()})
    piv = pd.concat([piv, total])
    for y in years:
        for m in range(1, 13):
            if m not in cov[y]: piv.loc[piv.index.get_level_values(1) == y, m] = np.nan   # 실적 없는 달은 0이 아닌 빈칸
    piv.columns = [f'{m}월' for m in range(1, 13)]
    piv['합계'] = piv.sum(axis=1)
    piv.index = pd.MultiIndex.from_tuples([(g, f'{y}년') for g, y in piv.index], names=[dim, '연도'])
    return piv
 
def ym_commentary(tidy, col, cov, year, dim, dim_label, fmt):
    common = ym_common(cov, year)
    if not common: return []
    lines = []
    span = ym_month_label(common)
    c, p = ym_sum(tidy, col, year, common), ym_sum(tidy, col, year - 1, common)
    pct = lambda a, b: f"{ym_growth(a, b):+.1%}" if pd.notna(ym_growth(a, b)) else "증감률 계산 불가"
    lines.append(f"**연간:** {year}년 {span} 실적은 {fmt(c)}로 전년 동기간 {fmt(p)} 대비 {fmt(c - p, True)} ({pct(c, p)})입니다.")
    gaps = {m: ym_sum(tidy, col, year, [m]) - ym_sum(tidy, col, year - 1, [m]) for m in common}
    if len(common) >= 2:
        hi, lo = max(gaps, key=gaps.get), min(gaps, key=gaps.get)
        up = sum(v > 0 for v in gaps.values())
        parts = [f"비교한 {len(common)}개월 중 {up}개월이 전년 같은 달보다 많습니다."]
        if gaps[hi] > 0: parts.append(f"증가가 가장 큰 달은 {hi}월({fmt(gaps[hi], True)})입니다.")
        if gaps[lo] < 0: parts.append(f"감소가 가장 큰 달은 {lo}월({fmt(gaps[lo], True)})입니다.")
        lines.append("**월별:** " + " ".join(parts))
    if len(common) >= 6:
        last3 = common[-3:]
        c3, p3 = ym_sum(tidy, col, year, last3), ym_sum(tidy, col, year - 1, last3)
        g3, g = ym_growth(c3, p3), ym_growth(c, p)
        if pd.notna(g3) and pd.notna(g):
            word = '좋아지는' if g3 > g + 0.02 else '나빠지는' if g3 < g - 0.02 else '비슷한'
            lines.append(f"**최근 흐름:** 최근 3개월({ym_month_label(last3)})은 전년 대비 {g3:+.1%}로, 전체 비교 구간({g:+.1%})보다 {word} 흐름입니다."
                         if word != '비슷한' else f"**최근 흐름:** 최근 3개월({ym_month_label(last3)})은 전년 대비 {g3:+.1%}로, 전체 비교 구간({g:+.1%})과 비슷합니다.")
    same = lambda y: tidy[(tidy['Year'] == y) & tidy['Month'].isin(common)].groupby(dim)[col].sum()
    diff = same(year).sub(same(year - 1), fill_value=0).sort_values(ascending=False)
    ups, downs = diff[diff > 0].head(3), diff[diff < 0].sort_values().head(3)
    names = lambda s: ', '.join(f"{k} {fmt(v, True)}" for k, v in s.items())
    if len(diff) > 1 and (len(ups) or len(downs)):
        lines.append(f"**{dim_label}별 요인:** " + " / ".join(x for x in [f"증가 {names(ups)}" if len(ups) else '', f"감소 {names(downs)}" if len(downs) else ''] if x))
    return lines
 
def ym_layout(fig, title, height=340):
    fig.update_layout(title=title, height=height, plot_bgcolor='rgba(0,0,0,0)', margin=dict(l=20, r=20, t=50, b=20), bargap=0.3,
                      legend=dict(orientation='h', yanchor='bottom', y=1.0, xanchor='right', x=1, title_text=''))
    return fig
 
def ym_yearly_chart(yearly, cov, year, scale, unit):
    v = yearly['매출액'] / scale
    x = [f"{i}<br>({m})" if len(cov[int(i[:-1])]) < 12 else i for i, m in zip(yearly.index, yearly['실적 월'])]
    fig = go.Figure(go.Bar(x=x, y=v, marker_color=[YM_COL_CURR if i == f'{year}년' else YM_COL_PREV for i in yearly.index],
                           text=[f'{a:,.0f}' for a in v], textposition='outside', cliponaxis=False, width=0.5,
                           hovertemplate="%{x}: %{y:,.0f} " + unit + "<extra></extra>"))
    fig.update_xaxes(type='category')
    fig.update_yaxes(gridcolor='#e6e6e6', range=[min(0, v.min() * 1.15), max(v.max() * 1.15, 1)])
    return ym_layout(fig, f'연도별 매출액 ({unit})')
 
def ym_monthly_chart(monthly, year, scale, unit):
    x = [f'{m}월' for m in range(1, 13)]
    fig = go.Figure()
    for y, color in [(year - 1, YM_COL_PREV), (year, YM_COL_CURR)]:
        v = monthly.loc[x, f'{y}년'] / scale
        fig.add_bar(x=x, y=v, name=f'{y}년', marker_color=color, hovertemplate=f"{y}년 " + "%{x}: %{y:,.0f} " + unit + "<extra></extra>")
    fig.update_yaxes(gridcolor='#e6e6e6')
    fig.update_layout(barmode='group', hovermode='x unified')
    return ym_layout(fig, f'월별 매출액 {year - 1}년 vs {year}년 ({unit})')
 
def ym_driver_chart(group_yearly, dim_label, year, span, scale, unit):
    d = group_yearly['증감'].drop('합계') / scale
    d = d[d.abs().round(2) > 0].sort_values()
    if d.empty: return None
    fig = go.Figure(go.Bar(x=d.values, y=[str(i) for i in d.index], orientation='h', marker_color=['#145A32' if v > 0 else '#B03A2E' for v in d],
                           text=[f'{v:+,.0f}' for v in d], textposition='outside', cliponaxis=False,
                           hovertemplate="%{y}: %{x:+,.0f} " + unit + "<extra></extra>"))
    pad = max(d.abs().max() * 0.18, 1)
    fig.update_xaxes(gridcolor='#e6e6e6', zeroline=True, zerolinecolor='#7f7f7f', range=[min(d.min(), 0) - pad, max(d.max(), 0) + pad])
    fig.update_yaxes(type='category', automargin=True)
    return ym_layout(fig, f'{dim_label}별 전년 동기간 대비 증감 ({year}년 {span}, {unit})', height=max(260, 90 + 30 * len(d)))
 
YM_TEXT_COLS = ('실적 월', '비교 구간')
def ym_is_pct(c): return '증감률' in str(c) or '구성비' in str(c)
def ym_is_total(label): return any(k in str(label) for k in ('합계', '소계')) and '나머지' not in str(label)
 
def ym_html(df, scale):
    """기존 보고서 표와 같은 모양(report-table)의 HTML 표"""
    import html as _h
    def cell(c, v):
        if c in YM_TEXT_COLS: return f'<td>{_h.escape(str(v))}</td>'
        if pd.isna(v): return '<td></td>'
        if '구성비' in str(c): return f'<td style="text-align:right">{v:.1%}</td>'
        if ym_is_pct(c):
            color, mark = ('#145A32', '▲') if v > 0 else ('#B03A2E', '▼') if v < 0 else ('#404040', '')
            return f'<td style="text-align:right"><span style="color:{color}">{v:+.1%} {mark}</span></td>'
        x = v / scale
        x = 0.0 if round(x) == 0 else x
        return f'<td style="text-align:right">{x:+,.0f}</td>' if c == '증감' else f'<td style="text-align:right">{x:,.0f}</td>'
    names = [str(n or '') for n in df.index.names]
    head = ''.join(f'<th>{_h.escape(n)}</th>' for n in names) + ''.join(f'<th>{_h.escape(str(c))}</th>' for c in df.columns)
    body, last = [], None
    for idx, row in zip(df.index, df.itertuples(index=False)):
        keys = idx if isinstance(idx, tuple) else (idx,)
        ths = ''
        if len(keys) == 2:
            if keys[0] != last:
                n = int((df.index.get_level_values(0) == keys[0]).sum())
                ths += f'<th class="row_heading" rowspan="{n}">{_h.escape(str(keys[0]))}</th>'
                last = keys[0]
            ths += f'<th class="row_heading">{_h.escape(str(keys[1]))}</th>'
        else:
            ths = f'<th class="row_heading">{_h.escape(str(keys[0]))}</th>'
        cls = ' class="total-row"' if ym_is_total(keys[0]) else ''
        body.append(f'<tr{cls}>{ths}' + ''.join(cell(c, v) for c, v in zip(df.columns, row)) + '</tr>')
    return f'<div class="table-container"><table class="report-table"><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'
 
def ym_excel(tables, tidy, comments, year, scale, unit, filters):
    """엑셀: 분석 시트(숫자 서식) + 엑셀 차트 + 피벗용 정리 데이터"""
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        wb = writer.book
        F = lambda **k: wb.add_format({'border': 1, 'border_color': '#d9d9d9', **k})
        hdr, title = F(bold=True, bg_color='#002060', font_color='white', align='center'), wb.add_format({'bold': True, 'font_size': 14, 'font_color': '#002060'})
        note = wb.add_format({'italic': True, 'font_color': '#595959'})
        fm = {(k, t): F(**({'num_format': n} if n else {}), **({'bold': True, 'bg_color': '#ffffe0'} if t else {}))
              for k, n in [('num', '#,##0'), ('diff', '+#,##0;-#,##0;0'), ('pct', '+0.0%;-0.0%;0.0%'), ('share', '0.0%'), ('txt', None)] for t in (False, True)}
        ws = wb.add_worksheet('요약')
        ws.write(0, 0, f'연도별·월별 매출 분석 (기준 연도 {year}년)', title)
        ws.write(1, 0, f"실적(ACT) 기준, 단위 {unit}. 증감률은 두 해 모두 실적이 있는 달끼리 비교" + (f". 필터: {' / '.join(filters)}" if filters else ''), note)
        for i, l in enumerate(comments, 3): ws.write(i, 0, '• ' + l.replace('**', ''))
        for name, df in tables.items():
            ws = wb.add_worksheet(name)
            nl = df.index.nlevels
            for j, n in enumerate(list(df.index.names) + list(df.columns)): ws.write(0, j, str(n or ''), hdr)
            for i, (idx, row) in enumerate(zip(df.index, df.itertuples(index=False)), 1):
                keys = idx if isinstance(idx, tuple) else (idx,)
                t = ym_is_total(keys[0])
                for j, k in enumerate(keys): ws.write_string(i, j, str(k), fm['txt', t])
                for j, (c, v) in enumerate(zip(df.columns, row), nl):
                    if c in YM_TEXT_COLS: ws.write_string(i, j, str(v), fm['txt', t])
                    elif pd.isna(v): ws.write_blank(i, j, None, fm['txt', t])
                    elif ym_is_pct(c): ws.write_number(i, j, float(v), fm['share' if '구성비' in str(c) else 'pct', t])
                    else: ws.write_number(i, j, float(v) / scale, fm['diff' if c == '증감' else 'num', t])
            ws.set_column(0, 0, 24); ws.set_column(1, nl + len(df.columns) - 1, 13)
            ws.freeze_panes(1, nl)
            if name in ('연도별', '월별_2개년'):
                ch = wb.add_chart({'type': 'column'})
                if name == '연도별':
                    k = 1 + list(df.columns).index('매출액')
                    ch.add_series({'name': [name, 0, k], 'categories': [name, 1, 0, len(df), 0], 'values': [name, 1, k, len(df), k],
                                   'fill': {'color': YM_COL_CURR}, 'data_labels': {'value': True}})
                    ch.set_legend({'none': True})
                else:
                    rows = [i for i, l in enumerate(df.index, 1) if re.fullmatch(r'\d+월', l)]
                    ref = lambda c: '=(' + ','.join(f"'{name}'!${chr(65 + c)}${r + 1}" for r in rows) + ')'
                    for c, color in [(1, YM_COL_PREV), (2, YM_COL_CURR)]:
                        ch.add_series({'name': [name, 0, c], 'categories': ref(0), 'values': ref(c), 'fill': {'color': color}})
                    ch.set_legend({'position': 'top'})
                ch.set_title({'name': f"{'연도별' if name == '연도별' else '월별'} 매출액 ({unit})", 'name_font': {'size': 12}})
                ch.set_y_axis({'num_format': '#,##0', 'major_gridlines': {'visible': True, 'line': {'color': '#e6e6e6'}}})
                ch.set_size({'width': 760, 'height': 320})
                ws.insert_chart(len(df) + 2, 0, ch)
        tidy.to_excel(writer, sheet_name='정리데이터', index=False)
        ws = writer.sheets['정리데이터']
        ws.set_column(0, tidy.shape[1] - 1, 14)
        ws.set_column(tidy.shape[1] - 4, tidy.shape[1] - 1, 16, wb.add_format({'num_format': '#,##0'}))
        ws.autofilter(0, 0, len(tidy), tidy.shape[1] - 1); ws.freeze_panes(1, 0)
    return output.getvalue()
 
def render_yearly_monthly_page(raw_df):
    tidy_all = ym_tidy(raw_df)
    if tidy_all.empty:
        st.warning("업로드한 데이터에 실적(Desc. = ACT) 행이 없습니다.")
        return
    # ---------- 사이드바: 보고 기준, 기준 연도, 필터 ----------
    measure = st.sidebar.selectbox("보고 기준", list(MEASURES), key='ym_measure')
    col, scale, unit, _ = MEASURES[measure]
    cov = ym_coverage(tidy_all, col)
    if not cov:
        st.warning(f"업로드한 데이터의 실적에 {measure} 값이 없습니다. 다른 보고 기준을 선택해 주세요.")
        return
    year = st.sidebar.selectbox("기준 연도 (전년과 월별 비교)", sorted(cov, reverse=True), key='ym_year')
    st.sidebar.markdown("### 🔎 필터")
    tidy, filters = tidy_all, []
    for label, c in YM_DIMS.items():
        sel = st.sidebar.multiselect(label, sorted(tidy_all[c].unique()), key=f'ym_flt_{c}', placeholder="전체")
        if sel:
            tidy = tidy[tidy[c].isin(sel)]
            filters.append(f"{label}: {', '.join(sel)}")
    if tidy[tidy['Year'].isin([year, year - 1])].empty:
        st.warning("선택한 필터에 해당하는 실적이 없습니다. 필터를 조정해 주세요.")
        return
 
    common, has_prev = ym_common(cov, year), (year - 1) in cov
    md = lambda s: s.replace('$', r'\$')      # 마크다운에서 $가 수식으로 바뀌지 않도록
    fmt = lambda v, sign=False: (f"{v / scale:+,.0f}" if sign else f"{v / scale:,.0f}") + unit
    st.caption(md(f"실적(ACT) 기준 · {measure} · 단위 {unit} · 증감률은 두 해 모두 실적이 있는 달끼리 비교" + (f" · 필터: {' / '.join(filters)}" if filters else "")))
    st.caption("업로드 파일의 실적 범위: " + " · ".join(f"{y}년 {ym_month_label(m)}" for y, m in sorted(cov.items())))
    if not has_prev:
        st.info(f"업로드한 파일에 {year - 1}년 실적이 없어 전년 비교는 표시되지 않습니다. 전년 실적이 함께 들어 있는 파일을 올리면 자동으로 채워집니다.")
    elif not common:
        st.info(f"{year - 1}년과 {year}년에 함께 실적이 있는 달이 없어 전년 비교는 표시되지 않습니다.")
 
    yearly, monthly = ym_yearly_table(tidy, col, cov), ym_monthly_table(tidy, col, cov, year)
    if not has_prev: monthly = monthly[[f'{year}년']]
 
    # ---------- 요약 ----------
    st.subheader("📌 요약")
    curr_total = ym_sum(tidy, col, year, cov[year])
    k1, k2, k3, k4 = st.columns(4)
    k1.metric(md(f"{year}년 {ym_month_label(cov[year])} ({unit})"), f"{curr_total / scale:,.0f}")
    if common:
        c_s, p_s = ym_sum(tidy, col, year, common), ym_sum(tidy, col, year - 1, common)
        g = ym_growth(c_s, p_s)
        k2.metric(f"전년 동기간 대비 ({ym_month_label(common)})", f"{g:+.1%}" if pd.notna(g) else "-", delta=md(f"{(c_s - p_s) / scale:+,.0f} {unit}"))
    else:
        k2.metric("전년 동기간 대비", "-")
    k3.metric(md(f"월평균 ({unit})"), f"{curr_total / len(cov[year]) / scale:,.0f}")
    by_month = {m: ym_sum(tidy, col, year, [m]) for m in cov[year]}
    best = max(by_month, key=by_month.get)
    k4.metric(md(f"최대 매출 월 ({unit})"), f"{best}월 · {by_month[best] / scale:,.0f}")
    comment_box = st.container()
 
    # ---------- 연도별 / 월별 ----------
    c1, c2 = st.columns([2, 3])
    c1.plotly_chart(ym_yearly_chart(yearly, cov, year, scale, unit), use_container_width=True, key='ym_fig_year')
    if has_prev:
        c2.plotly_chart(ym_monthly_chart(monthly, year, scale, unit), use_container_width=True, key='ym_fig_month')
    st.subheader("📌 연도별 매출액")
    st.markdown(ym_html(yearly, scale), unsafe_allow_html=True)
    st.subheader(f"📌 월별 매출액 ({f'{year - 1}년 vs ' if has_prev else ''}{year}년)")
    st.markdown(ym_html(monthly, scale), unsafe_allow_html=True)
 
    # ---------- 구분별 ----------
    st.markdown("---")
    dim_label = st.radio("구분 기준", list(YM_DIMS), horizontal=True, key='ym_dim')
    dim = YM_DIMS[dim_label]
    folded = ym_fold(tidy, dim, col, year, 15)
    g_year, g_month = ym_group_yearly(folded, dim, col, cov, year), ym_group_monthly(folded, dim, col, cov, year)
    if common:
        fig = ym_driver_chart(g_year, dim_label, year, ym_month_label(common), scale, unit)
        if fig is not None: st.plotly_chart(fig, use_container_width=True, key='ym_fig_driver')
    st.subheader(f"📌 {dim_label}별 연도 매출액")
    st.markdown(ym_html(g_year, scale), unsafe_allow_html=True)
    st.subheader(f"📌 {dim_label}별 월 매출액")
    st.markdown(ym_html(g_month, scale), unsafe_allow_html=True)
 
    comments = ym_commentary(tidy, col, cov, year, dim, dim_label, fmt)
    if comments: comment_box.markdown(md("\n".join(f"- {c}" for c in comments)))
 
    # ---------- 정리 데이터 / 내보내기 ----------
    with st.expander(f"🗂️ 정리 데이터 보기 (연·월·구분별 {len(tidy):,}행)"):
        st.dataframe(tidy, use_container_width=True, hide_index=True)
    tables = {'연도별': yearly, '월별_2개년': monthly,
              '구분별_연도': ym_group_yearly(tidy, dim, col, cov, year), '구분별_월': ym_group_monthly(tidy, dim, col, cov, year)}
    suffix = {'Rev. (€)': '', 'Rev. ($)': '_USD', 'Rev. ₩': '_KRW', "Q'ty": '_QTY'}[col]
    st.download_button("📊 엑셀 내려받기 (분석 표 + 차트 + 정리 데이터)", data=ym_excel(tables, tidy, comments, year, scale, unit, filters),
                       file_name=f"Yearly_Monthly_Sales_{year}{suffix}.xlsx", use_container_width=True, key='ym_download')
 
# ==========================================
# 6. 메인: 매출 보고서
# ==========================================
menu = st.sidebar.radio("메뉴", [MENU_FC, MENU_YM], key="menu")
# 다른 메뉴에 가 있는 동안 화면에 없는 메뉴의 필터·보고 기준이 초기화되지 않도록 유지
for _k in list(st.session_state.keys()):
    if (str(_k).startswith('flt_') or _k in ('measure', 'item_sel')) if menu == MENU_YM else \
       (str(_k).startswith('ym_flt_') or _k in ('ym_measure', 'ym_year', 'ym_dim')):
        st.session_state[_k] = st.session_state[_k]
uploaded_file = st.sidebar.file_uploader("월간 회의용 엑셀 데이터를 업로드하세요.", type=['xlsx', 'xlsm', 'xlsb', 'xls'], key="sales_uploader")
 
if menu == MENU_YM:
    st.title("📅 연도별·월별 매출 분석")
    if uploaded_file: render_yearly_monthly_page(load_and_preprocess(uploaded_file))
    else: st.info("👈 좌측 메뉴에서 '월간 회의용 엑셀 파일'을 업로드하시면 연도별·월별 매출 분석이 생성됩니다.")
    st.stop()
 
st.title("📊 매출 보고서 (Monthly Report)")
 
if uploaded_file:
    raw_df = load_and_preprocess(uploaded_file)
    # ---------- 보고 기준 (통화 / 수량) ----------
    # 위젯은 사이드바 맨 아래에 그리고, 값은 세션 상태에서 먼저 읽음 (변경 시 재실행되며 바로 반영)
    MEASURE = st.session_state.get('measure', '매출 (€)')
    if MEASURE not in MEASURES: MEASURE = '매출 (€)'
    VALUE_COL, SCALE, UNIT, RAW_UNIT = MEASURES[MEASURE]
    IS_QTY = VALUE_COL == "Q'ty"
    if VALUE_COL != 'Rev. (€)':
        raw_df = raw_df.copy()
        raw_df['Rev. (€)'] = raw_df[VALUE_COL]   # 내부 계산 열에 선택한 기준 값을 넣어 모든 리포트에 적용
    years = sorted(raw_df['Year'].unique())
    selected_year = st.sidebar.selectbox("연도", years, index=len(years)-1 if years else 0)
    months_avail = sorted(raw_df.loc[raw_df['Year'] == selected_year, 'Month'].unique())
    act_months = sorted(raw_df.loc[(raw_df['Year'] == selected_year) & (raw_df['Desc.'] == 'ACT'), 'Month'].unique())
    default_m = act_months[-1] if act_months else (months_avail[-1] if months_avail else 1)
    selected_month = st.sidebar.selectbox("월", months_avail, index=months_avail.index(default_m) if default_m in months_avail else 0)
 
    # ---------- [1] 공통 필터 ----------
    view_df, applied_filters = render_filters(raw_df)
    # [추가] Item 선택 (위젯은 사이드바 하단 '보고 기준' 아래, 값은 세션 상태에서 먼저 읽음)
    item_opts = sorted(x for x in raw_df['Item'].dropna().astype(str).str.strip().unique() if x not in ('', 'nan'))
    item_sel = [x for x in st.session_state.get('item_sel', []) if x in item_opts]
    if item_sel:
        view_df = view_df[view_df['Item'].astype(str).str.strip().isin(item_sel)]
        applied_filters = applied_filters + [f"Item: {', '.join(item_sel)}"]
 
    # ---------- [5] 표 옵션 ----------
    with st.sidebar.expander("⚙️ 표 옵션"):
        interactive_tables = st.toggle("정렬·검색 가능한 표로 보기", value=False)
        ACHI_BAND = st.slider("달성률 '보합(—)' 하한", 0.80, 1.00, 0.95, 0.01, format="%.2f")
        OTHERS_THRESHOLD = st.slider(U("Core HYU/KIA Others 합산 기준 (당월 ACT, K€)"), 0, 100, 10, 5) * SCALE
 
    fcs_sel = get_fc_cols(selected_year, selected_month)
    st.caption(U(f"보고 기준: {MEASURE} · 비교 기준: {' · '.join(fcs_sel)} 대비 ACT  (1~7월: 전년 FC3·FC1 표시, 달성률 FC1 / 8~12월: FC1·FC3 표시, 달성률 FC3) · 단위 K€")
               + (f"  ·  필터: {' / '.join(applied_filters)}" if applied_filters else ""))
    # FC는 기간으로 정한 라벨(Desc.)의 '보고 연도' 행에서 읽음 (예: 2026년 5월 → Desc.가 25 FC3·26 FC1인 2026년 행)
    missing = [fc for fc in fcs_sel if not ((raw_df['Desc.'] == fc) & (raw_df['Year'] == selected_year)).any()]
    if missing:
        st.warning(f"업로드한 데이터에 {selected_year}년 {', '.join(missing)} 자료(Desc.)가 없습니다. 해당 FC 수치는 0으로 표시됩니다.")
    # ---------- 보고 기준 위젯 (사이드바 하단) ----------
    st.sidebar.divider()
    st.sidebar.selectbox("보고 기준", list(MEASURES), index=list(MEASURES).index(MEASURE), key='measure',
                         help="매출(€·$·₩) 또는 수량(Q'ty)으로 모든 표·차트·설명을 만듭니다. 환율 환산(EX-RATE) 행은 € 기준에서만 표시됩니다.")
    st.sidebar.multiselect("Item", item_opts, key='item_sel', placeholder="전체",
                           help="선택한 Item만으로 모든 표·차트·설명·엑셀을 만듭니다. 비워 두면 전체입니다.")
    if view_df.empty:
        st.warning("선택한 필터에 해당하는 데이터가 없습니다. 필터를 조정해 주세요.")
        st.stop()
 
    reports_to_download = {}
    html_sections = []
 
    # ---------- 요약 ----------
    kpi = build_kpi_summary(view_df, selected_year, selected_month)
    commentary = build_commentary(view_df, selected_year, selected_month)
    st.subheader("📌 요약")
    render_kpi_tiles(kpi, selected_year, selected_month)
    st.markdown(U("\n".join(f"- {c}" for c in commentary)))
 
    # ---------- 추이 / [4] 누적 진도 ----------
    col1, col2 = st.columns(2)
    fig1 = None
    with col1:
        df_trend_data = build_trend_report(view_df, selected_year, selected_month)
        if not df_trend_data.empty:
            plot_df = df_trend_data.drop('TTL (K.€)').rename_axis('GRP').reset_index().melt(id_vars='GRP', var_name='Month', value_name='Rev')
            plot_df['Rev'] = plot_df['Rev'] / SCALE
            fig1 = px.bar(plot_df, x='Month', y='Rev', color='GRP', title=f'12 Months Revenue Trend by {TREND_GROUP_COL} (K.€)',
                          labels={'GRP': TREND_GROUP_COL, 'Rev': 'K.€'},
                          color_discrete_map={'HYU': '#002060', 'KIA': '#c00000', 'GM': '#7f7f7f', '(미지정)': '#d9d9d9'})
            fig1.update_layout(height=320, plot_bgcolor='rgba(0,0,0,0)', yaxis=dict(showgrid=True, gridcolor='#e6e6e6'),
                               margin=dict(l=20, r=20, t=40, b=20), legend_title_text='')
            st.plotly_chart(unitize_fig(fig1), use_container_width=True)
    with col2:
        fig_cum = build_monthly_combo_chart(view_df, selected_year, selected_month)   # 누적 진도 → 월별 ACT·FC + 달성률
        st.plotly_chart(fig_cum, use_container_width=True)
 
    # ---------- [2] FC vs ACT + 드릴다운 ----------
    st.subheader("📌 CPS별 FC 대비 ACT  ·  막대를 클릭하면 프로젝트 상세")
    fig2 = build_fc_vs_act_chart(view_df, selected_year, selected_month)
    clicked_cps = None
    if fig2 is not None:
        event = st.plotly_chart(fig2, use_container_width=True, on_select="rerun", selection_mode="points", key="fc_chart")
        try:
            pts = event.selection.points if event else []
            if pts: clicked_cps = str(pts[0].get('x'))
        except Exception:
            clicked_cps = None
    cps_opts = sorted(view_df['CPS'].dropna().astype(str).unique())
    dcol1, dcol2 = st.columns([3, 1])
    drill_opts = ['(선택 안 함)'] + cps_opts
    drill_cps = dcol1.selectbox("드릴다운 CPS", drill_opts,
                                index=drill_opts.index(clicked_cps) if clicked_cps in drill_opts else 0)
    drill_ytd = dcol2.radio("구간", ["당월", "YTD"], horizontal=True, key="drill_scope") == "YTD"
    if drill_cps != '(선택 안 함)':
        fig_d, tbl_d = build_project_drill(view_df, selected_year, selected_month, drill_cps, ytd=drill_ytd)
        if fig_d is None:
            st.info(f"{drill_cps}: 해당 구간 데이터가 없습니다.")
        else:
            st.plotly_chart(fig_d, use_container_width=True)
            t_show, t_cfg = to_interactive_frame(tbl_d)
            st.dataframe(t_show, column_config=t_cfg, use_container_width=True, hide_index=True)
 
    # ---------- [3] 차이 분해 워터폴 ----------
    st.subheader("📌 FC → ACT 차이 분해")
    w1, w2, w3, w4 = st.columns([1, 1, 1, 1])
    wf_fc = w1.radio("기준 FC", fcs_sel, index=len(fcs_sel) - 1, format_func=fc_short, horizontal=True, key="wf_fc")
    wf_ytd = w2.radio("구간", ["당월", "YTD"], horizontal=True, key="wf_scope") == "YTD"
    wf_by = w3.radio("분해 단위", ["CPS", "Project"], horizontal=True, key="wf_by",
                     format_func=lambda x: "CPS" if x == "CPS" else "프로젝트")
    wf_top = w4.slider("표시 항목 수", 3, 15, 8, key="wf_top")
    fig_wf = build_gap_waterfall(view_df, selected_year, selected_month, wf_fc, by=wf_by, ytd=wf_ytd, top_n=wf_top)
    if fig_wf is not None:
        st.plotly_chart(fig_wf, use_container_width=True)
    else:
        st.info("해당 구간에 비교할 데이터가 없습니다.")
 
    st.markdown("---")
 
    # ---------- 상세 표 ----------
    def show(title, html, key=None, df=None):
        st.subheader(U(f"📌 {title}"))
        if interactive_tables and df is not None:
            t_show, t_cfg = to_interactive_frame(df)
            st.dataframe(t_show, column_config=t_cfg, use_container_width=True, hide_index=True)
        else:
            st.markdown(html, unsafe_allow_html=True)
        html_sections.append((title, html))
        if key is not None: reports_to_download[key] = df
 
    if not df_trend_data.empty:
        show(f"Sales Revenue Trend ({TREND_GROUP_COL} 기준)", render_trend_html_table(df_trend_data), "12M_Trend_Report", df_trend_data)
 
    df_cps, p_col, c_col = build_summary_report(view_df, ['CPS'], selected_year, selected_month, 'TTL (K.€)')
    if not df_cps.empty:
        show("CPS별 매출액 요약", render_html_view(df_cps, c_col), "CPS_Summary", df_cps)
 
    df_biz_type, c_col = get_biz_type_detailed_report(view_df, selected_year, selected_month)
    if not df_biz_type.empty:
        show("DIRECT & COMMISSION 매출액 요약", render_html_view(df_biz_type, c_col, apply_color=True), "Biz_Type_Summary", df_biz_type)
 
    df_pe_raw = view_df[view_df['Business Type'].str.contains("Power", case=False, na=False)].copy()
    if not df_pe_raw.empty:
        df_pe_raw['Cust. GR'] = df_pe_raw['Group 2'].replace({'HYU': 'HKMC', 'KIA': 'HKMC'})
        df_pe_summary, p_col, c_col = build_summary_report(
            df_pe_raw[df_pe_raw['Cust. GR'] == 'HKMC'], ['Cust. GR', 'KOx'], selected_year, selected_month,
            total_label='PE Biz Rev. TTL (K.€)', sort_by_current_act=True, add_ex_rate=True)
        if not df_pe_summary.empty:
            show("Sales Revenue: Power Electronics", render_html_view(df_pe_summary, c_col, apply_color=True), "PE_HKMC_Summary", df_pe_summary)
 
    df_item_raw = view_df[view_df['Item'].isin(['ICCU1', 'ICCU2', 'VCMS'])]
    df_item, p_col, c_col = build_summary_report(df_item_raw, ['Item'], selected_year, selected_month, 'TTL (K.€)', index_names=['CPS'], sort_by_current_act=True)
    if not df_item.empty:
        show("PE Item 매출액 요약", render_html_view(df_item, c_col), "Item_Summary", df_item)
 
    df_core_grp, c_col = get_core_biz_summary_report(view_df, selected_year, selected_month)
    if not df_core_grp.empty:
        show("Core Biz Summary", render_html_view(df_core_grp, c_col, apply_color=True), "Core_Biz_Grp1_Summary", df_core_grp)
 
    sheet_notes = {}
    for filter_key, display_name in BIZ_CONFIG.items():
        df_biz, phase_names = get_biz_report(view_df, filter_key, selected_year, selected_month)
        if not df_biz.empty:
            key = f"{display_name.replace(' ', '_')}_Detailed"
            show(f"Sales Revenue: {display_name}", render_biz_html_table(df_biz, phase_names[0], apply_color=True), key, df_biz)
            # [추가] 설명란: PE = 아이템군별(ICCU1&VCMS 전체 프로젝트 / ICCU2 주요 프로젝트 + 판매 수량), Core = 달성률 설명 프로젝트
            note = (build_pe_comment if filter_key == 'Power' else build_core_comment)(view_df, selected_year, selected_month)
            note_html = render_comment_box(note)
            if note:
                t, h = html_sections[-1]
                html_sections[-1] = (t, h + note_html)
                sheet_notes[key] = note
 
    # ---------- [추가] Others 상세 (HYU/KIA별 Others에 합쳐진 프로젝트) ----------
    st.markdown("---")
    for filter_key, display_name in [('Power', BIZ_CONFIG['Power']), ('Core', BIZ_CONFIG['Core'])]:
        title = f"Others 상세: {display_name}"
        df_oth, oth_phases = get_others_detail_report(view_df, filter_key, selected_year, selected_month)
        if df_oth.empty:
            st.subheader(U(f"📌 {title}"))
            st.caption("Others로 합쳐진 프로젝트가 없습니다.")
            continue
        show(title, render_biz_html_table(df_oth, oth_phases[0], apply_color=True),
             f"{display_name.replace(' ', '_')}_Others_Detail", df_oth)
 
    # ---------- 내보내기 (현재 필터 기준) ----------
    if reports_to_download:
        st.write("---")
        st.subheader("📥 보고서 내보내기" + ("  (현재 필터 적용본)" if applied_filters else ""))
        if applied_filters:
            commentary = [f"필터: {' / '.join(applied_filters)}"] + commentary
        fname = f"Monthly_Closing_Report_{selected_year}_{selected_month:02d}" + ("" if VALUE_COL == "Rev. (€)" else "_" + {"Rev. ($)": "USD", "Rev. ₩": "KRW", "Q'ty": "QTY"}.get(VALUE_COL, ""))
        st.download_button("📊 엑셀 (요약 시트 + 상세, 숫자 서식)",
                           data=to_excel_report(reports_to_download, kpi, commentary, selected_year, selected_month, notes=sheet_notes),
                           file_name=f"{fname}.xlsx", use_container_width=True)
else:
    st.info("👈 좌측 메뉴에서 '월간 회의용 엑셀 파일'을 업로드하시면 요약 리포트가 생성됩니다.")
 

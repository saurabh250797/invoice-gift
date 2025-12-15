import streamlit as st
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.enums import TA_LEFT, TA_RIGHT, TA_CENTER
from num2words import num2words
import io
import datetime

# --- CONFIGURATION ---
st.set_page_config(page_title="Invoice Generator (PDF)", layout="wide")

# --- INITIALIZATION & CLEANUP ---
# 1. Initialize 'invoice_items' if it doesn't exist
if 'invoice_items' not in st.session_state:
    st.session_state.invoice_items = []

# 2. Safety Check: If data exists from an old version (missing new tax keys), clear it to prevent errors.
if st.session_state.invoice_items:
    # Check the first item to see if it has the new keys
    if 'cgst_rate' not in st.session_state.invoice_items[0]:
        st.session_state.invoice_items = []

# --- PDF GENERATION FUNCTION ---
def generate_pdf(seller, buyer, invoice, items_list):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=30, leftMargin=30, topMargin=30, bottomMargin=30)
    elements = []
    
    # --- FOOTER CALLBACK (Fixed at bottom of page) ---
    def add_footer(canvas, doc):
        canvas.saveState()
        canvas.setFont('Helvetica-Oblique', 9) 
        
        # 1. Subject to Jurisdiction (Bottom Line 1)
        canvas.drawCentredString(A4[0]/2, 1.1 * cm, f"SUBJECT TO {seller['jurisdiction']} JURISDICTION")
        
        # 2. Computer Generated Text (Bottom Line 2)
        canvas.drawCentredString(A4[0]/2, 0.7 * cm, "This is a Computer Generated Invoice")
        
        canvas.restoreState()

    # Styles
    styles = getSampleStyleSheet()
    style_normal = styles["Normal"]
    style_normal.fontName = "Helvetica"
    style_normal.fontSize = 10
    style_normal.leading = 12

    style_bold = ParagraphStyle(
        'Bold', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=10, leading=12
    )
    style_header = ParagraphStyle(
        'Header', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=12, leading=14
    )
    style_right = ParagraphStyle(
        'Right', parent=styles['Normal'], alignment=TA_RIGHT
    )

    # --- 1. HEADER SECTION ---
    seller_text = [
        Paragraph(f"{seller['name']}", style_header),
        Paragraph(f"{seller['address']}", style_normal),
        Paragraph(f"GSTIN: {seller['gst']}", style_normal),
        Paragraph(f"State: {seller['state']}", style_normal),
        Paragraph(f"Contact: {seller['contact']}", style_normal),
    ]
    
    invoice_text = [
        Paragraph(f"<b>Invoice No:</b> {invoice['no']}", style_normal),
        Paragraph(f"<b>Date:</b> {invoice['date']}", style_normal),
        Paragraph(f"<b>Payment Mode:</b> {invoice['payment_mode']}", style_normal),
        Spacer(1, 10),
        Paragraph(f"<b>Consignee / Buyer:</b>", style_bold),
        Paragraph(f"{buyer['name']}", style_normal),
        Paragraph(f"{buyer['address']}", style_normal),
        Paragraph(f"GSTIN: {buyer['gst']}", style_normal),
    ]

    data_header = [[seller_text, invoice_text]]
    t_header = Table(data_header, colWidths=[9*cm, 9*cm])
    t_header.setStyle(TableStyle([
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('GRID', (0,0), (-1,-1), 0.5, colors.black),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
        ('TOPPADDING', (0,0), (-1,-1), 6),
        ('BOTTOMPADDING', (0,0), (-1,-1), 6),
    ]))
    elements.append(t_header)
    elements.append(Spacer(1, 12))

    # --- 2. ITEMS TABLE ---
    headers = ["SI", "Description", "HSN", "Qty", "Rate", "Unit", "Amount"]
    data_items = [headers]
    
    total_taxable = 0
    total_cgst = 0
    total_sgst = 0
    total_cess = 0
    
    tax_summary = {} 

    for idx, item in enumerate(items_list):
        qty = float(item.get('qty', 0))
        rate = float(item.get('rate', 0))
        base = qty * rate
        
        cgst_rate = float(item.get('cgst_rate', 0))
        sgst_rate = float(item.get('sgst_rate', 0))
        cess_rate = float(item.get('cess_rate', 0))
        
        cgst_amt = base * (cgst_rate / 100)
        sgst_amt = base * (sgst_rate / 100)
        cess_amt = base * (cess_rate / 100)
        
        total_taxable += base
        total_cgst += cgst_amt
        total_sgst += sgst_amt
        total_cess += cess_amt

        hsn = item.get('hsn', 'General')
        if hsn not in tax_summary:
            tax_summary[hsn] = {
                'taxable': 0, 
                'cgst_rate': cgst_rate, 'cgst_amt': 0,
                'sgst_rate': sgst_rate, 'sgst_amt': 0,
                'cess_rate': cess_rate, 'cess_amt': 0
            }
        
        tax_summary[hsn]['taxable'] += base
        tax_summary[hsn]['cgst_amt'] += cgst_amt
        tax_summary[hsn]['sgst_amt'] += sgst_amt
        tax_summary[hsn]['cess_amt'] += cess_amt

        row = [
            str(idx + 1),
            Paragraph(item.get('desc', ''), style_normal),
            hsn,
            f"{qty}",
            f"{rate:.2f}",
            item.get('unit', ''),
            f"{base:.2f}"
        ]
        data_items.append(row)

    # --- 3. TOTALS ROWS ---
    grand_total = total_taxable + total_cgst + total_sgst + total_cess
    grand_total_rounded = round(grand_total)
    round_off = grand_total_rounded - grand_total

    def add_summary(label, value):
        return ["", "", "", "", "", label, f"{value:.2f}"]

    data_items.append(add_summary("Total Taxable:", total_taxable))
    data_items.append(add_summary("Add CGST:", total_cgst))
    data_items.append(add_summary("Add SGST:", total_sgst))
    if total_cess > 0:
        data_items.append(add_summary("Add Cess:", total_cess))
    data_items.append(add_summary("Round Off:", round_off))
    
    row_final = ["", "", "", "", "", "Total:", f"{grand_total_rounded:.2f}"]
    data_items.append(row_final)

    t_items = Table(data_items, colWidths=[1*cm, 6.5*cm, 2.5*cm, 2*cm, 2*cm, 2.5*cm, 2.5*cm])
    
    style_items = [
        ('GRID', (0,0), (-1,-1), 0.5, colors.black),
        ('BACKGROUND', (0,0), (-1,0), colors.lightgrey),
        ('ALIGN', (3,1), (-1,-1), 'RIGHT'),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('PADDING', (0,0), (-1,-1), 6),
        ('FONTNAME', (-2,-1), (-1,-1), 'Helvetica-Bold')
    ]
    t_items.setStyle(TableStyle(style_items))
    elements.append(t_items)
    elements.append(Spacer(1, 12))

    # --- 4. WORDS & TAX TABLE ---
    amt_words = num2words(grand_total_rounded, lang='en_IN').title() + " Only"
    elements.append(Paragraph(f"<b>Amount Chargeable (in words):</b><br/>Indian Rupees {amt_words}", style_normal))
    elements.append(Spacer(1, 12))

    elements.append(Paragraph("<b>Tax Amount Breakdown:</b>", style_normal))
    elements.append(Spacer(1, 6))
    
    tax_headers = ["HSN/SAC", "Taxable", "CGST Rate", "Amt", "SGST Rate", "Amt", "Cess Rate", "Amt", "Total Tax"]
    tax_data = [tax_headers]
    
    total_tax_amt = 0
    for hsn, d in tax_summary.items():
        row_tax_total = d['cgst_amt'] + d['sgst_amt'] + d['cess_amt']
        row = [
            hsn,
            f"{d['taxable']:.2f}",
            f"{d['cgst_rate']}%",
            f"{d['cgst_amt']:.2f}",
            f"{d['sgst_rate']}%",
            f"{d['sgst_amt']:.2f}",
            f"{d['cess_rate']}%",
            f"{d['cess_amt']:.2f}",
            f"{row_tax_total:.2f}"
        ]
        tax_data.append(row)
        total_tax_amt += row_tax_total

    tax_data.append(["Total", "", "", "", "", "", "", "", f"{total_tax_amt:.2f}"])

    t_tax = Table(tax_data, colWidths=[2.5*cm, 2.5*cm, 2*cm, 2*cm, 2*cm, 2*cm, 2*cm, 2*cm, 2.5*cm])
    t_tax.setStyle(TableStyle([
        ('GRID', (0,0), (-1,-1), 0.5, colors.black),
        ('BACKGROUND', (0,0), (-1,0), colors.whitesmoke),
        ('FONTSIZE', (0,0), (-1,-1), 8),
        ('ALIGN', (1,0), (-1,-1), 'RIGHT'),
    ]))
    elements.append(t_tax)
    
    tax_words = num2words(round(total_tax_amt), lang='en_IN').title() + " Only"
    elements.append(Spacer(1, 6))
    elements.append(Paragraph(f"Tax Amount (in words): {tax_words}", style_normal))
    elements.append(Spacer(1, 20))

    # --- 5. FOOTER (PAN, BANK, SIG) ---
    left_footer = [
        Paragraph(f"<b>Company's PAN:</b> {seller['pan']}", style_normal),
        Spacer(1, 6),
        Paragraph("<b>Bank Details:</b>", style_bold),
        Paragraph(f"Name: {seller['bank_name']}", style_normal),
        Paragraph(f"A/C No: {seller['bank_ac']}", style_normal),
        Paragraph(f"IFSC: {seller['bank_ifsc']}", style_normal),
        Paragraph(f"Branch: {seller['bank_branch']}", style_normal),
        Spacer(1, 6),
        Paragraph("<b>Declaration:</b><br/>We declare that this invoice shows the actual price of the goods described and that all particulars are true and correct.", style_normal)
    ]
    
    right_footer = [
        Spacer(1, 20),
        Paragraph(f"for <b>{seller['name']}</b>", style_right),
        Spacer(1, 30),
        Paragraph("Authorised Signatory", style_right)
    ]

    data_footer = [[left_footer, right_footer]]
    t_footer = Table(data_footer, colWidths=[9*cm, 9*cm])
    t_footer.setStyle(TableStyle([
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('LEFTPADDING', (0,0), (-1,-1), 0),
        ('RIGHTPADDING', (0,0), (-1,-1), 0),
    ]))
    elements.append(t_footer)

    doc.build(elements, onFirstPage=add_footer, onLaterPages=add_footer)
    buffer.seek(0)
    return buffer

# ================= STREAMLIT UI =================

st.title("📄 Invoice Generator (Rahul Laha)")

with st.expander("📝 Seller & Buyer Details", expanded=True):
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Seller Details")
        s_name = st.text_input("Firm Name", "RAHUL LAHA")
        s_addr = st.text_area("Address", "KAMALPUR, BANKURA")
        s_gst = st.text_input("Seller GSTIN", "19ANGPL3216N1ZP")
        s_state = st.text_input("State", "West Bengal, Code: 19")
        s_contact = st.text_input("Contact", "7209619976")
        s_pan = st.text_input("PAN", "ANGPL3216N")
        s_juris = st.text_input("Jurisdiction", "BANKURA")
        
        st.markdown("---")
        st.caption("Bank Details (Will appear below PAN)")
        b_bank_name = st.text_input("Bank Name", "STATE BANK OF INDIA")
        b_ac_no = st.text_input("Bank A/C No", "43968921579")
        b_ifsc = st.text_input("IFSC Code", "SBIN0061615")
        b_branch = st.text_input("Branch", "Natunganj")

    with c2:
        st.subheader("Buyer & Invoice Info")
        inv_no = st.text_input("Invoice No", "70001")
        inv_date = st.date_input("Date", datetime.date(2025, 12, 15))
        pay_mode = st.text_input("Payment Terms", "")
        st.markdown("---")
        b_name = st.text_input("Buyer Name", "Chhatna Panchayat Samiti")
        b_addr = st.text_area("Buyer Address", "Chhatna, BANKURA")
        b_gst = st.text_input("Buyer GSTIN", "")

st.markdown("---")

st.subheader("📦 Add Items")
with st.form("item_form", clear_on_submit=True):
    c1, c2, c3, c4, c5 = st.columns([3, 1.5, 1, 1, 1.5])
    with c1: i_desc = st.text_input("Description")
    with c2: i_hsn = st.text_input("HSN Code")
    with c3: i_qty = st.number_input("Qty", min_value=0.0, step=1.0)
    with c4: i_unit = st.text_input("Unit", "NO")
    with c5: i_rate = st.number_input("Rate (Rs)", min_value=0.0, step=0.01)

    st.caption("Tax Details")
    c6, c7, c8 = st.columns(3)
    with c6:
        i_cgst = st.number_input("CGST %", min_value=0.0, step=0.5, value=9.0) 
    with c7:
        i_sgst = st.number_input("SGST %", min_value=0.0, step=0.5, value=9.0)
    with c8:
        i_cess = st.number_input("Cess %", min_value=0.0, step=0.5, value=1.0)

    if st.form_submit_button("➕ Add Item"):
        if i_desc and i_qty > 0:
            st.session_state.invoice_items.append({
                "desc": i_desc, "hsn": i_hsn, "qty": i_qty, 
                "unit": i_unit, "rate": i_rate, 
                "cgst_rate": i_cgst, "sgst_rate": i_sgst, "cess_rate": i_cess
            })
            st.success("Item Added!")
        else:
            st.error("Please enter Description and Quantity")

if st.session_state.invoice_items:
    st.write("### Items Preview")
    df = pd.DataFrame(st.session_state.invoice_items)
    
    # Calc totals for preview
    df['Base'] = df['qty'] * df['rate']
    df['Total Tax'] = df['Base'] * ((df['cgst_rate'] + df['sgst_rate'] + df['cess_rate'])/100)
    df['Grand Total'] = df['Base'] + df['Total Tax']
    
    st.dataframe(df)
    
    if st.button("🗑️ Clear All Items"):
        st.session_state.invoice_items = []
        st.rerun()

st.markdown("---")

if st.button("🚀 Generate PDF Invoice"):
    if not st.session_state.invoice_items:
        st.error("Please add items first.")
    else:
        seller_data = {
            "name": s_name, "address": s_addr, "gst": s_gst, 
            "state": s_state, "contact": s_contact, "pan": s_pan, "jurisdiction": s_juris,
            "bank_name": b_bank_name, "bank_ac": b_ac_no, "bank_ifsc": b_ifsc, "bank_branch": b_branch
        }
        buyer_data = {"name": b_name, "address": b_addr, "gst": b_gst}
        inv_data = {
            "no": inv_no, "date": inv_date.strftime("%d-%b-%Y"), 
            "payment_mode": pay_mode
        }
        
        pdf_bytes = generate_pdf(seller_data, buyer_data, inv_data, st.session_state.invoice_items)
        
        st.download_button(
            label="⬇️ Download Invoice PDF",
            data=pdf_bytes,
            file_name=f"Invoice_{inv_no.replace('/', '-')}.pdf",
            mime="application/pdf"
        )
"""Packing List PDF Template"""


from services.pdf_security import esc, esc_deep, esc_multiline

def render(*, packing_list, items_html, packed_at):
    # `items_html` kommt fertig aufgebaut und bleibt unberuehrt.
    packing_list = esc_deep(packing_list)
    return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>Pickliste {packing_list.get('packing_list_number', '')}</title>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 40px; }}
                .header {{ text-align: center; margin-bottom: 30px; }}
                .info {{ margin-bottom: 20px; }}
                table {{ width: 100%; border-collapse: collapse; margin-bottom: 20px; }}
                th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
                th {{ background-color: #f2f2f2; }}
                .totals {{ margin-top: 20px; font-weight: bold; }}
            </style>
        </head>
        <body>
            <div class="header">
                <h1>Pickliste</h1>
                <h2>{packing_list.get('packing_list_number', '')}</h2>
            </div>
            
            <div class="info">
                <p><strong>Erstellt am:</strong> {packed_at.strftime('%d.%m.%Y %H:%M')}</p>
                <p><strong>Gepackt von:</strong> {packing_list.get('packed_by', '')}</p>
                <p><strong>Anzahl Pakete:</strong> {packing_list.get('number_of_packages', 0)}</p>
            </div>
            
            <table>
                <thead>
                    <tr>
                        <th>Artikel</th>
                        <th>Art.-Nr.</th>
                        <th style="text-align: center;">Menge</th>
                        <th style="text-align: right;">Gewicht/Einheit (kg)</th>
                        <th style="text-align: right;">Gesamtgewicht (kg)</th>
                        <th>Besondere Hinweise</th>
                    </tr>
                </thead>
                <tbody>{items_html}</tbody>
            </table>
            
            <div class="totals">
                <p>Gesamtgewicht: {float(packing_list.get('total_weight', 0)):.2f} kg</p>
                <p>Gesamtvolumen: {float(packing_list.get('total_volume', 0)):.3f} m³</p>
            </div>
            
            {f'<div class="info"><strong>Spezielle Anweisungen:</strong><br>{packing_list.get("special_instructions", "")}</div>' if packing_list.get('special_instructions') else ''}
        </body>
        </html>
        """

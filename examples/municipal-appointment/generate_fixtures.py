# /// script
# requires-python = ">=3.11"
# dependencies = ["Pillow==13.0.0", "reportlab==5.1.3"]
# ///
"""Recreate the two binary fixtures next to this file. No network or clock inputs."""

from pathlib import Path

import reportlab
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

HERE = Path(__file__).resolve().parent
FONTS = Path(reportlab.__file__).resolve().parent / "fonts"


def letter() -> None:
    image = Image.new("RGB", (1654, 2339), "white")
    draw = ImageDraw.Draw(image)
    ink = "#151b22"
    accent = "#173749"

    def line(x, y, value, size=32, *, bold=False, color=ink):
        font = ImageFont.truetype(str(FONTS / ("VeraBd.ttf" if bold else "Vera.ttf")), size)
        draw.text((x, y), value, font=font, fill=color)

    x = 136
    draw.rectangle((x, 114, x + 13, 242), fill=accent)
    line(x + 48, 102, "Stadt Lindenhafen", 65, bold=True, color=accent)
    line(x + 50, 196, "Bürgerservice  |  Einwohnerkarten", 35)
    draw.line((x, 302, 1518, 302), fill=accent, width=4)
    line(x, 371, "Stadt Lindenhafen · Rathausplatz 1 · 27499 Lindenhafen", 23)
    line(x, 444, "Frau Mara Neumann", 35)
    line(x, 492, "Birkenweg 7", 35)
    line(x, 540, "27499 Lindenhafen", 35)
    line(x, 682, "Aktenzeichen: LH-2027-0142")
    line(1070, 682, "8. Januar 2027")
    line(x, 805, "Ihr Termin zur Einwohnerkarte", 52, bold=True)
    line(x, 940, "Sehr geehrte Frau Neumann,")
    line(x, 1034, "für Ihren Antrag auf eine Einwohnerkarte haben wir einen Termin")
    line(x, 1086, "bei unserem Bürgerservice für Sie reserviert.")
    draw.line((x, 1204, 1518, 1204), fill=accent, width=3)
    line(x, 1240, "Dienstag, 19. Januar 2027, 10:00 bis 11:00 Uhr", 37, bold=True)
    line(x, 1313, "Bürgerservice, Rathausplatz 1, 27499 Lindenhafen", 34)
    draw.line((x, 1400, 1518, 1400), fill=accent, width=3)
    line(x, 1467, "Bitte bringen Sie diese Unterlagen mit:", 35, bold=True)
    line(x + 16, 1544, "1. Einen gültigen Personalausweis oder Reisepass im Original.")
    line(x + 16, 1603, "2. Einen Wohnsitznachweis (höchstens drei Monate alt).")
    line(x + 60, 1662, "Eine Stromrechnung auf Ihren Namen mit Ihrer Anschrift genügt.")
    line(x, 1792, "Bitte bestätigen Sie den Termin bis Freitag, 15. Januar 2027,")
    line(x, 1846, "per E-Mail an termine@lindenhafen.example.")
    line(x, 1980, "Mit freundlichen Grüßen")
    line(x, 2041, "Ihr Bürgerservice Lindenhafen")
    draw.line((x, 2168, 1518, 2168), fill=accent, width=2)
    line(x, 2214, "Fiktives Muster für Klartext", 24)
    line(1320, 2214, "Seite 1 von 1", 24)
    image.save(HERE / "letter.png", dpi=(200, 200))


def bill() -> None:
    folder = HERE / "documents"
    folder.mkdir(exist_ok=True)
    pdf = canvas.Canvas(str(folder / "stromrechnung.pdf"), pagesize=A4, invariant=1)
    pdf.setTitle("Stromrechnung Dezember 2026")
    pdf.setAuthor("Hafenstrom Lindenhafen GmbH (fiktiv)")
    pdf.setFillColorRGB(0.08, 0.2, 0.25)
    pdf.rect(0, 746, A4[0], 96, fill=1, stroke=0)
    pdf.setFillColorRGB(1, 1, 1)
    pdf.setFont("Helvetica-Bold", 26)
    pdf.drawString(48, 789, "Hafenstrom Lindenhafen")
    pdf.setFont("Helvetica", 11)
    pdf.drawString(48, 767, "Energie für unsere Stadt")
    pdf.setFillColorRGB(0.08, 0.10, 0.12)

    def line(y, value, *, size=12, bold=False):
        pdf.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        pdf.drawString(48, y, value)

    line(699, "Hafenstrom Lindenhafen GmbH · Am Kai 4 · 27499 Lindenhafen", size=9)
    line(663, "Frau Mara Neumann")
    line(645, "Birkenweg 7")
    line(627, "27499 Lindenhafen")
    line(553, "Stromrechnung Dezember 2026", size=22, bold=True)
    line(515, "Rechnungsdatum: 5. Januar 2027")
    line(492, "Rechnungsnummer: HS-2027-0086")
    line(469, "Vertragspartnerin: Mara Neumann")
    line(446, "Lieferanschrift: Birkenweg 7, 27499 Lindenhafen")
    line(423, "Abrechnungszeitraum: 01.12.2026 bis 31.12.2026")
    pdf.line(48, 391, 547, 391)
    line(361, "Verbrauch (143 kWh zu 0,32 EUR/kWh)")
    pdf.drawRightString(547, 361, "45,76 EUR")
    line(335, "Grundpreis Dezember")
    pdf.drawRightString(547, 335, "9,52 EUR")
    pdf.line(48, 314, 547, 314)
    line(287, "Rechnungsbetrag (inkl. MwSt.)", bold=True)
    pdf.drawRightString(547, 287, "55,28 EUR")
    line(235, "Den Betrag buchen wir wie vereinbart am 20. Januar 2027 ab.")
    line(114, "Kundenservice: service@hafenstrom.example", size=10)
    line(74, "Fiktives Muster für Klartext", size=9)
    pdf.drawRightString(547, 74, "Seite 1 von 1")
    pdf.showPage()
    pdf.save()


if __name__ == "__main__":
    letter()
    bill()

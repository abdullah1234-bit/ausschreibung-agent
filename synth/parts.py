"""Building blocks for invented tender documents, and long texts that every tender can reuse."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Fact:
    """A sentence that belongs in the answer key."""

    id: str  # the same id twice = the same fact in two places, finding one is enough
    kind: str
    topic: str
    text: str
    must: bool = True
    date: str | None = None
    amount: float | None = None


@dataclass(frozen=True)
class Heading:
    text: str


@dataclass(frozen=True)
class Table:
    rows: list  # each cell is a str or a Fact


# Normal functions of the software. NOT knock-out criteria, so a good reader leaves them out.
FUNCTIONS = [
    "Die Startseite zeigt die fünf am häufigsten genutzten Dienstleistungen an.",
    "Redaktionelle Inhalte können zeitgesteuert veröffentlicht und wieder zurückgezogen werden.",
    "Bilder werden beim Hochladen automatisch in die benötigten Größen umgerechnet.",
    "Die Suche schlägt bereits während der Eingabe passende Begriffe vor und verzeiht einfache Tippfehler.",
    "Formulare lassen sich über einen grafischen Editor ohne Programmierkenntnisse anlegen und ändern.",
    "Eingaben in Formularen werden zwischengespeichert, so dass Nutzende die Bearbeitung später fortsetzen können.",
    "Das System versendet nach Abschluss eines Vorgangs eine Eingangsbestätigung per E-Mail.",
    "Administratorinnen und Administratoren können Rollen anlegen und ihnen einzelne Rechte zuweisen.",
    "Änderungen an Stammdaten werden mit Datum, Uhrzeit und Benutzerkennung protokolliert.",
    "Listen können nach allen Spalten sortiert, gefiltert und als CSV-Datei ausgegeben werden.",
    "Ein Dashboard stellt offene, laufende und abgeschlossene Vorgänge als Diagramm dar.",
    "Die Oberfläche passt sich an Bildschirme von Mobiltelefonen, Tablets und Arbeitsplatzrechnern an.",
    "Termine können in gängige Kalenderprogramme übernommen werden.",
    "Dokumente werden vor der Speicherung auf Schadsoftware geprüft.",
    "Für jede Seite kann eine sprechende Internetadresse vergeben werden.",
    "Das System stellt eine Testumgebung bereit, die vom Echtbetrieb getrennt ist.",
    "Vorlagen für Bescheide können mit Platzhaltern versehen und zentral gepflegt werden.",
    "Eine Wiedervorlage erinnert die Sachbearbeitung an unerledigte Vorgänge.",
    "Die Schnittstelle zum Dokumentenmanagementsystem überträgt Akten einschließlich ihrer Metadaten.",
    "Nutzende können zwischen einer hellen und einer dunklen Darstellung wechseln.",
    "Nachrichten an die Verwaltung können mit Anlagen von bis zu 20 MB versehen werden.",
    "Die Statistik erfasst Seitenaufrufe ohne personenbezogene Daten.",
    "Veraltete Inhalte werden der Redaktion nach zwölf Monaten zur Prüfung vorgelegt.",
    "Adressfelder werden gegen das amtliche Straßenverzeichnis geprüft.",
    "Der Zahlungsverkehr wird über die vorhandene E-Payment-Plattform abgewickelt.",
    "Zu jedem Vorgang lassen sich interne Notizen erfassen, die nach außen nicht sichtbar sind.",
    "Die Übersetzung der Navigation in weitere Sprachen ist ohne Programmierung möglich.",
    "Beim Löschen eines Benutzerkontos werden offene Vorgänge auf eine Vertretung übertragen.",
    "Serienbriefe können aus einer Trefferliste heraus erzeugt werden.",
    "Störungsmeldungen werden auf einer Hinweisseite eingeblendet.",
]

# Contract terms for after the award. They hold dates, amounts and "muss", but are no bidding requirements.
CONTRACT = [
    ("Vergütung", "Die Vergütung erfolgt nach Abnahme der jeweiligen Teilleistung. Rechnungen sind innerhalb von 30 Kalendertagen nach Zugang einer prüffähigen Rechnung zur Zahlung fällig. Ein Skonto wird nicht vereinbart. Reisekosten sind mit den angebotenen Tagessätzen abgegolten."),
    ("Abnahme", "Der Auftraggeber prüft die gelieferten Leistungen innerhalb von vier Wochen. Festgestellte Mängel werden in drei Klassen eingeteilt. Bei betriebsverhindernden Mängeln wird die Abnahme verweigert. Der Auftragnehmer beseitigt die Mängel unverzüglich und stellt die Leistung erneut zur Abnahme bereit."),
    ("Mitwirkung des Auftraggebers", "Der Auftraggeber benennt eine Projektleitung und stellt die erforderlichen Zugänge sowie Testdaten bereit. Er stellt Besprechungsräume und einen Arbeitsplatz im Rathaus kostenfrei zur Verfügung. Entscheidungen trifft er in der Regel innerhalb von zehn Arbeitstagen."),
    ("Reaktionszeiten", "Während der Servicezeit von Montag bis Freitag, 8:00 bis 17:00 Uhr, beginnt der Auftragnehmer bei betriebsverhindernden Störungen innerhalb von vier Stunden mit der Bearbeitung. Bei betriebsbehindernden Störungen gilt eine Frist von einem Arbeitstag, bei leichten Störungen von fünf Arbeitstagen."),
    ("Vertragsstrafe", "Überschreitet der Auftragnehmer einen verbindlichen Termin aus Gründen, die er zu vertreten hat, kann der Auftraggeber für jeden Werktag 0,2 Prozent des Auftragswertes als Vertragsstrafe verlangen, höchstens jedoch 5 Prozent des Auftragswertes."),
    ("Haftung", "Die Parteien haften unbeschränkt bei Vorsatz und grober Fahrlässigkeit. Bei leichter Fahrlässigkeit ist die Haftung je Schadensfall auf 500.000 Euro und insgesamt auf das Doppelte des Auftragswertes begrenzt. Die Haftung für Schäden an Leben, Körper und Gesundheit bleibt unberührt."),
    ("Nutzungsrechte", "Der Auftraggeber erhält an den für ihn erstellten Programmen ein einfaches, zeitlich und räumlich unbeschränktes Nutzungsrecht. Er darf die Programme ändern und durch Dritte ändern lassen. Der Quellcode wird spätestens mit der Schlussrechnung übergeben."),
    ("Datenschutz", "Soweit der Auftragnehmer personenbezogene Daten verarbeitet, schließen die Parteien nach Zuschlagserteilung einen Vertrag zur Auftragsverarbeitung nach Art. 28 DSGVO. Der Auftragnehmer verpflichtet die eingesetzten Personen auf Vertraulichkeit."),
    ("Laufzeit und Kündigung", "Der Vertrag über die Pflege läuft zunächst 48 Monate. Er verlängert sich zweimal um jeweils zwölf Monate, wenn der Auftraggeber nicht mit einer Frist von drei Monaten zum Ende der Laufzeit widerspricht. Das Recht zur Kündigung aus wichtigem Grund bleibt unberührt."),
    ("Geheimhaltung", "Beide Parteien behandeln alle nicht offenkundigen Informationen vertraulich, die ihnen im Rahmen der Zusammenarbeit bekannt werden. Diese Pflicht besteht nach Ende des Vertrages für fünf Jahre fort. Veröffentlichungen über das Projekt bedürfen der Zustimmung des Auftraggebers."),
    ("Personalwechsel", "Der Auftragnehmer tauscht die eingesetzte Projektleitung nur aus wichtigem Grund aus. Die Ersatzperson verfügt über eine vergleichbare Qualifikation. Die Einarbeitung der Ersatzperson erfolgt auf Kosten des Auftragnehmers."),
    ("Schlussbestimmungen", "Es gilt deutsches Recht unter Ausschluss des UN-Kaufrechts. Mündliche Nebenabreden bestehen nicht. Sollte eine Bestimmung unwirksam sein, bleibt der Vertrag im Übrigen wirksam. Änderungen bedürfen der Textform."),
]


def functions(prefix: str, start: int, end: int) -> list:
    return [f"{prefix}-{number + 1:03d}: {FUNCTIONS[number]}" for number in range(start, end)]


MODULES = [
    "Antragstellung", "Sachbearbeitung", "Archiv", "Auswertung", "Benutzerverwaltung",
    "Schriftverkehr", "Zahlungen", "Widersprüche", "Fristenkontrolle", "Datenübernahme",
]


def long_list(prefix: str, modules: list[str]) -> list:
    """Many pages of normal functions, to test long documents."""
    blocks = []
    for module in modules:
        blocks += [Heading(f"Modul {module}"), f"Das Modul {module} umfasst die folgenden Funktionen."]
        blocks += [f"{prefix}-{module[:3].upper()}-{n:02d}: {text}" for n, text in enumerate(FUNCTIONS, 1)]
    return blocks


def contract(start: int = 0, end: int = len(CONTRACT)) -> list:
    blocks = []
    for number, (title, text) in enumerate(CONTRACT[start:end], 1):
        blocks += [Heading(f"§ {number} {title}"), text]
    return blocks

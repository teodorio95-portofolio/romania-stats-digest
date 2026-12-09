"""What the digest tracks: one entry per series, with its exact source slice and how to read it.

kind "rate":  the value is already a percentage (inflation, unemployment, growth rates);
              changes and the gap to the EU are in percentage points.
kind "level": the value is a level (EUR/kWh, an index); changes and the gap are relative %.
higher:       "good", "bad" or None (neutral); decides the tone and the rank wording.
floor:        the smallest move (pp for rates, % for levels) that counts as a real move.
"""

from __future__ import annotations

from dataclasses import dataclass, field

EUROSTAT_API = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/{dataset}"
EUROSTAT_VIEW = "https://ec.europa.eu/eurostat/databrowser/view/{dataset}/default/table?lang=en"
ECB_API = "https://data-api.ecb.europa.eu/service/data/{flow}/{key}?format=csvdata&startPeriod={start}"
ECB_VIEW = "https://data.ecb.europa.eu/data/datasets/{flow}/{flow}.{key}"

EU_AGGREGATE = "EU27_2020"
EU27 = (
    "BE", "BG", "CZ", "DK", "DE", "EE", "IE", "EL", "ES", "FR", "HR", "IT", "CY", "LV",
    "LT", "LU", "HU", "MT", "NL", "AT", "PL", "PT", "RO", "SI", "SK", "FI", "SE",
)  # fmt: skip

# Freshness: the newest Romanian period must end within this many days, or it is old news.
MAX_AGE_DAYS = {"M": 125, "Q": 200, "S": 250}
HISTORY_START = {"M": "2015-01", "Q": "2015-Q1", "S": "2015-S1"}

TOPICS = {
    "preturi": "Prețuri",
    "munca": "Muncă",
    "economie": "Economie",
    "locuinte": "Locuințe și credite",
    "buget": "Finanțe publice",
    "energie": "Energie",
}


@dataclass(frozen=True)
class Series:
    id: str
    topic: str
    label: str
    short: str  # for the subject line
    freq: str  # M, Q or S
    kind: str  # rate or level
    dataset: str
    filters: dict[str, str] = field(default_factory=dict)
    source: str = "eurostat"  # or "ecb"
    unit: str = "%"
    decimals: int = 1
    higher: str | None = None
    floor: float = 0.5
    eu_rank: bool = True
    eu_key: str | None = None  # ECB only: the euro-area series compared against
    eu_label: str = "UE27"
    why: str = ""
    signed: bool = False  # the value is itself a change: print it with + or −

    @property
    def link(self) -> str:
        if self.source == "ecb":
            return ECB_VIEW.format(flow=self.dataset, key=self.filters["key"])
        return EUROSTAT_VIEW.format(dataset=self.dataset)

    @property
    def source_name(self) -> str:
        return "BCE (MIR)" if self.source == "ecb" else f"Eurostat ({self.dataset})"


SERIES: tuple[Series, ...] = (
    Series(
        id="inflatie",
        topic="preturi",
        label="Inflația anuală (IAPC)",
        short="inflație",
        freq="M",
        kind="rate",
        dataset="prc_hicp_minr",
        filters={"coicop18": "TOTAL", "unit": "RCH_A"},
        higher="bad",
        floor=0.3,
        why="Indicele armonizat, comparabil între țări; diferă puțin de IPC-ul INS.",
    ),
    Series(
        id="somaj",
        topic="munca",
        label="Rata șomajului",
        short="șomaj",
        freq="M",
        kind="rate",
        dataset="une_rt_m",
        filters={"age": "TOTAL", "sex": "T", "unit": "PC_ACT", "s_adj": "SA"},
        higher="bad",
        floor=0.2,
        why="Ajustată sezonier, după metodologia BIM (nu șomajul înregistrat la ANOFM).",
    ),
    Series(
        id="somaj_tineri",
        topic="munca",
        label="Șomajul tinerilor sub 25 de ani",
        short="șomaj tineri",
        freq="M",
        kind="rate",
        dataset="une_rt_m",
        filters={"age": "Y_LT25", "sex": "T", "unit": "PC_ACT", "s_adj": "SA"},
        higher="bad",
        floor=1.0,
    ),
    Series(
        id="cost_munca",
        signed=True,
        topic="munca",
        label="Costul orar al muncii, față de anul trecut",
        short="cost muncă",
        freq="Q",
        kind="rate",
        dataset="lc_lci_r2_q",
        filters={"nace_r2": "B-S", "lcstruct": "D1_D4_MD5", "unit": "PCH_SM", "s_adj": "CA"},
        floor=1.0,
        why="Salarii plus contribuții, pe oră lucrată; aproximează creșterea salariilor nominale.",
    ),
    Series(
        id="pib",
        signed=True,
        topic="economie",
        label="PIB real, față de același trimestru de anul trecut",
        short="PIB",
        freq="Q",
        kind="rate",
        dataset="namq_10_gdp",
        filters={"na_item": "B1GQ", "unit": "CLV_PCH_SM", "s_adj": "SCA"},
        higher="good",
        floor=0.5,
    ),
    Series(
        id="retail",
        signed=True,
        topic="economie",
        label="Vânzările cu amănuntul (volum), față de anul trecut",
        short="retail",
        freq="M",
        kind="rate",
        dataset="sts_trtu_m",
        filters={"indic_bt": "VOL_SLS", "nace_r2": "G47", "unit": "PCH_SM", "s_adj": "CA"},
        higher="good",
        floor=2.0,
        why="Cel mai rapid semnal despre consum: cât cumpără gospodăriile, fără efectul prețurilor.",
    ),
    Series(
        id="industrie",
        signed=True,
        topic="economie",
        label="Producția industrială, față de anul trecut",
        short="industrie",
        freq="M",
        kind="rate",
        dataset="sts_inpr_m",
        filters={"indic_bt": "PRD", "nace_r2": "B-D", "unit": "PCH_SM", "s_adj": "CA"},
        higher="good",
        floor=2.0,
    ),
    Series(
        id="turism",
        signed=True,
        topic="economie",
        label="Înnoptări în cazare turistică, față de anul trecut",
        short="turism",
        freq="M",
        kind="rate",
        dataset="tour_occ_nim",
        filters={"c_resid": "TOTAL", "nace_r2": "I551-I553", "unit": "PCH_SM"},
        higher="good",
        floor=3.0,
    ),
    Series(
        id="preturi_locuinte",
        signed=True,
        topic="locuinte",
        label="Prețurile locuințelor, față de anul trecut",
        short="prețuri locuințe",
        freq="Q",
        kind="rate",
        dataset="prc_hpi_q",
        filters={"purchase": "TOTAL", "unit": "RCH_A"},
        floor=1.0,
        why="Indice din tranzacții reale (noi și vechi), nu din prețurile cerute în anunțuri.",
    ),
    Series(
        id="autorizatii",
        topic="locuinte",
        label="Autorizații de construire rezidențiale (suprafață, 2021 = 100)",
        short="autorizații",
        freq="M",
        kind="level",
        dataset="sts_cobp_m",
        filters={"indic_bt": "BPRM_SQM", "cpa2_1": "CPA_F41001_X_410014", "unit": "I21", "s_adj": "SCA"},
        unit="",
        floor=10.0,
        eu_rank=False,
        why="Semnal timpuriu pentru oferta de locuințe noi peste 1–3 ani.",
    ),
    Series(
        id="dae_ipotecar",
        topic="locuinte",
        label="Costul total (DAE) al creditelor noi pentru locuințe în lei",
        short="DAE ipotecar",
        freq="M",
        kind="rate",
        source="ecb",
        dataset="MIR",
        filters={"key": "M.RO.B.A2C.A.C.A.2250.RON.N"},
        eu_key="M.U2.B.A2C.A.C.A.2250.EUR.N",
        eu_label="zona euro (EUR)",
        decimals=2,
        higher="bad",
        floor=0.15,
        eu_rank=False,
        why="Dobânda plus costurile, pentru creditele noi din luna respectivă.",
    ),
    Series(
        id="deficit",
        topic="buget",
        label="Soldul bugetului general (% din PIB)",
        short="deficit",
        freq="Q",
        kind="rate",
        dataset="gov_10q_ggnfa",
        filters={"na_item": "B9", "sector": "S13", "unit": "PC_GDP", "s_adj": "SCA"},
        higher="good",
        floor=0.5,
        why="Metodologia europeană (ESA), ajustat sezonier; diferă de execuția cash a MF.",
    ),
    Series(
        id="datorie",
        topic="buget",
        label="Datoria publică (% din PIB)",
        short="datorie",
        freq="Q",
        kind="rate",
        dataset="gov_10q_ggdebt",
        filters={"na_item": "GD", "sector": "S13", "unit": "PC_GDP"},
        higher="bad",
        floor=1.0,
    ),
    Series(
        id="curent",
        topic="energie",
        label="Prețul curentului pentru gospodării (cu taxe)",
        short="curent",
        freq="S",
        kind="level",
        dataset="nrg_pc_204",
        filters={
            "siec": "E7000",
            "nrg_cons": "KWH2500-4999",
            "unit": "KWH",
            "tax": "I_TAX",
            "currency": "EUR",
        },
        unit=" €/kWh",
        decimals=4,
        higher="bad",
        floor=5.0,
        why="Consum tipic de 2.500–5.000 kWh pe an, în euro.",
    ),
    Series(
        id="gaz",
        topic="energie",
        label="Prețul gazului pentru gospodării (cu taxe)",
        short="gaz",
        freq="S",
        kind="level",
        dataset="nrg_pc_202",
        filters={"siec": "G3000", "nrg_cons": "GJ20-199", "unit": "KWH", "tax": "I_TAX", "currency": "EUR"},
        unit=" €/kWh",
        decimals=4,
        higher="bad",
        floor=5.0,
    ),
)

BY_ID = {s.id: s for s in SERIES}

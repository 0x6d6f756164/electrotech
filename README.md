# Power Balance Tool

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![PyQt6](https://img.shields.io/badge/GUI-PyQt6-green)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

**Desktop application to size a low-voltage electrical installation (NF C 15-100) and estimate its medium-voltage electricity bill.**

Describe a source and a list of circuits (motors, lamps, sockets...), press **Calculer**, and get the breaker, cable section and voltage drop of every circuit, the power balance and capacitor bank, the phase and neutral currents, a phase-balancing proposal, the electricity bill with and without compensation, and a comparison between two installations or scenarios.

Built as a mini-project for the *Électrotechnique de base* course (Génie Industriel, École Mohammadia d'Ingénieurs). The interface and the in-app help are in French; the code identifiers are in English and the docstrings in French.

## Features

- **Cable sizing** following the rule Ib ≤ In ≤ Iz: breaker choice, base capacity from the standard tables, temperature and grouping corrections, voltage drop (resistance and reactance, with the drop already used upstream) and minimum section. Each result says which rule decided the section.
- **Power balance and compensation:** P, Q, S and cos φ per board and overall, capacitor bank sized to a target cos φ (rounded up to the bank step), capacitance in star and delta.
- **Phase and neutral currents** as phasors, before and after compensation, with interactive diagrams (hover for details, mouse-wheel zoom, drag to pan).
- **Phase balancing:** a deterministic local search (greedy start, random restarts, moves and swaps) that minimises the neutral current plus the gap between phases. It proposes, and the user confirms.
- **Medium-voltage bill:** hourly load profiles, tariff slots by season, transformer losses, fixed premium, reactive-energy penalty and VAT, computed with and without the capacitor bank, with the yearly saving.
- **Comparison and scenarios:** installation A against B on 27 indicators, or against a modified copy of A (aluminium cables, ambient temperature + X °C, loads + X %, another target cos φ, no compensation, balanced phases). Scenario values are adjustable.
- **Six load types** (three-phase and single-phase motor, LED, lamp, socket, generic) with the motor winding connection (star or delta) chosen from the nameplate voltage.
- **Import** from Excel (`.xlsx`, `.xlsm`, `.xls`), OpenDocument (`.ods`), `.csv`, `.tsv`, `.txt` or `.json`; **save** to `.json` or `.csv`; **export** results to **PDF** and **Excel**.
- Light and dark themes, seven result tabs, tooltips and an in-app guide generated from the code.

## Getting started

Requirements: Python 3.10 or newer (developed and tested on 3.12).

```bash
git clone https://github.com/0x6d6f756164/electrotech.git
cd electrotech
pip install -r requirements.txt
python main.py
```

The application starts empty. Add loads with **Ajouter une charge…**, or open an installation file with **Ouvrir un fichier…**. A file needs a *Circuits* sheet (or CSV) with at least the columns *Circuit*, *Phases*, *S (kVA)* and *cos φ*; an optional *Source* sheet gives the network.

Old `.xls` files need the optional `xlrd` package (`pip install xlrd`).

## How it works

The code follows the MVC pattern, and the calculation chain lives entirely in `models/`:

```
loads → installation → totals → compensation, cables, billing, balancing → analysis
```

Pressing **Calculer** sends the form and the circuits to `models/analysis.py`, which sizes every circuit, adds up the powers, sizes the capacitor bank, computes the phase currents and the bill, and returns one result object that the window displays. A single invalid circuit or an impossible bill never stops the rest of the study.

## Project structure

```
electrotech/
├── main.py            entry point: connects project, controller and window
├── models/            the calculations (no GUI code)
│   ├── loads.py           nameplate to P, Q, S and current
│   ├── installation.py    source, circuits, conditions, validation
│   ├── totals.py          totals, phase and neutral currents (phasors)
│   ├── compensation.py    capacitor bank
│   ├── cables.py          breaker, section, capacity, voltage drop
│   ├── billing.py         hourly load, tariff, transformer losses, bill
│   ├── balancing.py       phase balancing search
│   └── analysis.py        runs the whole study in one call
├── controllers/       state and actions (no GUI code)
│   ├── project.py, controller.py   application state and user actions
│   ├── fields.py, load_types.py    table columns and load types
│   ├── importer.py, readers.py, writers.py   file reading and writing
│   ├── comparison.py, scenarios.py, assumptions.py
│   └── tables.py, phasors.py, help_text.py, balance_summary.py
├── ui/                PyQt6 window, charts, diagrams, theme, icons
├── report/            PDF and Excel export
├── data/              reference values (JSON)
└── requirements.txt
```

## Reference data

Every number used by the calculations is in `data/`, so values can be changed without touching the code:

| File | Content |
|---|---|
| `cables.json` | standard sections and breaker ratings, base capacities by insulation, method, material and conductors, temperature and grouping factors, resistivity and reactance |
| `tariff.json` | energy price per slot and season, subscribed power, fixed premium and fee, VAT, reactive-energy rule |
| `transformer.json` | rated power, no-load and load losses |
| `assumptions.json` | default ambient temperature, installation method and insulation, voltage-drop limits, default power factors, target cos φ |

The first key of each file, `_STATUS`, records where its values come from. The capacity and correction tables follow NF C 15-100; the tariff is a medium-voltage grid dated 2025-01-10 and **must be checked before being used for a real bill**.

## Accuracy and limits

Results were checked against calculation sheets produced with Caneco BT for an industrial substation: on the reference cases, load currents agree within 1 % and cumulated voltage drops within 0.05 percentage point.

This is an educational tool, not a certified design tool. It does **not** compute short-circuit currents, breaking capacity, selectivity, motor starting current or harmonics, and it does not size the neutral conductor. A design must be validated by a qualified engineer.

Possible improvements: layout-specific grouping tables, short-circuit and selectivity checks, motor starting, neutral sizing.

## En bref (français)

Application de bureau (Python, PyQt6) qui dimensionne une installation basse tension selon la NF C 15-100 : calibre, section et chute de tension de chaque circuit, bilan de puissance et batterie de condensateurs, courants de phase et de neutre, équilibrage des phases, facture MT avec et sans compensation, comparaison de scénarios. Projet de l'EMI (Génie Industriel, Électrotechnique de base). Lancement : `pip install -r requirements.txt` puis `python main.py`. Toutes les valeurs de référence sont dans `data/*.json`.

## License

Released under the [MIT License](LICENSE).

## Author

Designed and coded by Mouad E.G . Thanks to my teammates for collecting the data and writing the project report, and to the EMI teaching staff.

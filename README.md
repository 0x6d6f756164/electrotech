# Mini-projet : dimensionnement électrique BT et facture MT

    pip install -r requirements.txt
    pytest            # tests (no Qt needed for them)
    python demo.py    # console demo on the data center preset
    python main.py    # the GUI

## Architecture (MVC)

    MODEL       engine/   physics, pure Python: loads, cables (capacity with installation conditions), totals, compensation, balancing, billing, analysis
                app/project.py   the state: source, circuits, target cos phi, last result
                app/fields.py    one line per table column: header + how to show / parse it
                app/balance_summary.py  text of the 'balance the phases?' confirmation
                app/tables.py     the result tables and texts, shared by the window, the Excel export and the PDF report
                app/help_text.py  the guide (tab Aide), tooltips and comparison hints; built from the code, checked by tests/test_help.py
                app/comparison.py indicators of an installation, differences A vs B with a verdict, the two sides (ComparisonState)
                app/scenarios.py  ready-made variants of an installation (balanced phases, aluminium, +10 C, no compensation...)
                app/load_types.py  one entry per load type (motor, lamp, socket...): nameplate fields -> Circuit
    VIEW        ui/main_window.ui + ui/main_window.py   passive: shows data, forwards clicks
                ui/circuit_table_model.py               Qt adapter between the table and project.circuits
                ui/add_load_dialog.ui + .py             'add a load' dialog, form built from load_types
                ui/charts.py                            the four result charts (sections, voltage drops, powers, currents)
                ui/theme.py                             ALL colors, the Qt stylesheet and the chart style (light and dark themes)
                ui/icons/                               arrow images used by the stylesheet (python tools/make_icons.py redraws them)
                ui/layout.py                            column rule of the tables: fit the content, then share the spare width evenly
                ui/zoom.py                              mouse wheel zoom, drag to move, double-click to reset (any matplotlib canvas)
                ui/plots.py                             matplotlib drawing of the current diagrams + hover tooltips
                app/phasors.py                          arrows (one per circuit, chained per phase), tooltip texts, hover geometry
    CONTROLLER  app/controller.py   handles user actions, edits the Project, tells the View what to show
                main.py             creates the three parts and connects them

    user clicks "Calculer" -> View forwards -> Controller.calculate()
        -> reads the form -> Project.calculate() -> engine.analyze() -> Controller.view.show_results()

    The controller and the model never import Qt, so tests/test_controller.py runs it with a fake view.

    data/     tables as JSON (cables.json, tariff.json, transformer.json: all PLACEHOLDERS, see the _STATUS line of each)
    presets/  installations as JSON (data_center.json = prototype from the company schema)

## Data from the team
    data/templates/donnees_projet_template.xlsx   the workbook the data/analysis team fills in (python tools/make_template.py rebuilds it)
    docs/DEMANDE_DONNEES.md                       what we ask them for, by priority
    docs/CHECKLIST.md                             project checklist (design and aesthetics is the last item)
    The app opens a filled workbook directly ("Ouvrir un fichier", .xlsx): sheets Source and Circuits are read today.
    tools/intake.py                               python tools/intake.py check|apply workbook.xlsx : checks the team's workbook, compares the program with
                                                  the hand-calculated cases, then writes data/*.json (old files are backed up first)
    data/assumptions.json                         modelling choices (default cos phi per load type, voltage-drop limits, ambient temperature...)
    report/   export of the results: excel.py (one sheet per tab) and pdf.py (summary, tables, diagrams, charts, bill; matplotlib only)
    app/readers.py    any file -> plain rows (xlsx, xlsm, ods, xls, csv, tsv, txt); app/importer.py finds the columns and parses the values; app/writers.py saves CSV

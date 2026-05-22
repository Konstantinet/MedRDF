import os
import sys
import tempfile
import shutil
from pathlib import Path
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                               QPushButton, QTextEdit, QLabel, QFileDialog, QListWidget,
                               QTabWidget, QLineEdit, QGroupBox, QProgressBar, QMessageBox,
                               QCheckBox, QSplitter)
from PySide6.QtCore import QThread, Signal, Qt,QUrl
from PySide6.QtWebEngineWidgets import QWebEngineView
from loguru import logger
from PySide6.QtWebEngineCore import QWebEngineProfile, QWebEngineSettings

from use_cases import BuildOntologyUseCase, QueryDiagnosisUseCase
from rdf_utils import RdfStore, RdfValidator, SparqlValidator
from config import settings
from graph_visualizer import GraphVisualizer  # новый модуль


class BuildOntologyThread(QThread):
    finished_signal = Signal(object)  # (rdf_string, error_message) or exception
    progress_signal = Signal(str)

    def __init__(self, file_path, is_pdf, external_files, auto_validate, max_retries):
        super().__init__()
        self.file_path = file_path
        self.is_pdf = is_pdf
        self.external_files = external_files
        self.auto_validate = auto_validate
        self.max_retries = max_retries

    def run(self):
        try:
            self.progress_signal.emit("Extracting text from document...")
            use_case = BuildOntologyUseCase()
            # Новый метод, который возвращает RDF строку и путь (или ошибку)
            rdf_string, output_path = use_case.execute(
                self.file_path, self.is_pdf, self.external_files,
                auto_validate=self.auto_validate,
                max_retries=self.max_retries
            )
            self.progress_signal.emit("Generation finished.")
            self.finished_signal.emit((rdf_string, output_path))
        except Exception as e:
            logger.exception(e)
            self.finished_signal.emit(e)


class QueryThread(QThread):
    finished_signal = Signal(object)
    progress_signal = Signal(str)

    def __init__(self, ontology_path, symptoms):
        super().__init__()
        self.ontology_path = ontology_path
        self.symptoms = symptoms

    def run(self):
        try:
            self.progress_signal.emit("Generating SPARQL query...")
            use_case = QueryDiagnosisUseCase(self.ontology_path)
            results = use_case.execute(self.symptoms)
            self.finished_signal.emit(results)
        except Exception as e:
            logger.exception(e)
            self.finished_signal.emit(e)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Clinical Ontology RAG - Diagnosis Assistant")
        self.setMinimumSize(1000, 700)

        self.current_ontology_path = None
        self.current_rdf_string = None
        self.external_ontologies = []

        self.setup_ui()

    def setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)

        # Tab widget
        tabs = QTabWidget()
        main_layout.addWidget(tabs)

        # --- Tab 1: Build Ontology ---
        build_tab = QWidget()
        build_layout = QVBoxLayout(build_tab)

        # File selection
        file_group = QGroupBox("Clinical Guidelines Document")
        file_layout = QVBoxLayout(file_group)
        self.file_path_edit = QLineEdit()
        self.file_path_edit.setPlaceholderText("Path to PDF or text file...")
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self.browse_file)
        file_row = QHBoxLayout()
        file_row.addWidget(self.file_path_edit)
        file_row.addWidget(browse_btn)
        file_layout.addLayout(file_row)

        self.pdf_checkbox = QPushButton("Treat as PDF (checked)")
        self.pdf_checkbox.setCheckable(True)
        self.pdf_checkbox.setChecked(True)
        self.pdf_checkbox.clicked.connect(self.toggle_pdf_check)
        file_layout.addWidget(self.pdf_checkbox)
        build_layout.addWidget(file_group)

        # External ontologies
        ext_group = QGroupBox("External Ontologies (e.g., SNOMED)")
        ext_layout = QVBoxLayout(ext_group)
        self.ext_list = QListWidget()
        ext_layout.addWidget(self.ext_list)
        add_ext_btn = QPushButton("Add ontology file")
        add_ext_btn.clicked.connect(self.add_external_ontology)
        ext_layout.addWidget(add_ext_btn)
        remove_ext_btn = QPushButton("Remove selected")
        remove_ext_btn.clicked.connect(self.remove_external_ontology)
        ext_layout.addWidget(remove_ext_btn)
        build_layout.addWidget(ext_group)

        # Generation options
        options_group = QGroupBox("Generation Options")
        options_layout = QHBoxLayout(options_group)
        self.auto_validate_cb = QCheckBox("Auto-validate & retry (3 attempts)")
        self.auto_validate_cb.setChecked(False)
        options_layout.addWidget(self.auto_validate_cb)
        build_layout.addWidget(options_group)

        # Build button and progress
        self.build_btn = QPushButton("Generate Ontology")
        self.build_btn.clicked.connect(self.start_build)
        build_layout.addWidget(self.build_btn)
        self.build_progress = QProgressBar()
        self.build_progress.setRange(0, 0)
        self.build_progress.hide()
        build_layout.addWidget(self.build_progress)
        self.build_status = QLabel("Ready")
        build_layout.addWidget(self.build_status)

        # RDF text display
        rdf_group = QGroupBox("Generated RDF (Turtle)")
        rdf_layout = QVBoxLayout(rdf_group)
        self.rdf_text_edit = QTextEdit()
        self.rdf_text_edit.setFontFamily("Courier New")
        self.rdf_text_edit.setReadOnly(False)  # можно редактировать перед сохранением
        rdf_layout.addWidget(self.rdf_text_edit)

        rdf_buttons = QHBoxLayout()
        self.save_rdf_btn = QPushButton("Save RDF to file...")
        self.save_rdf_btn.clicked.connect(self.save_rdf_to_file)
        self.validate_rdf_btn = QPushButton("Validate RDF syntax")
        self.validate_rdf_btn.clicked.connect(self.validate_current_rdf)
        rdf_buttons.addWidget(self.save_rdf_btn)
        rdf_buttons.addWidget(self.validate_rdf_btn)
        rdf_layout.addLayout(rdf_buttons)
        build_layout.addWidget(rdf_group)

        build_layout.addStretch()
        tabs.addTab(build_tab, "1. Build Ontology")

        # --- Tab 2: Query Diagnosis ---
        query_tab = QWidget()
        query_layout = QVBoxLayout(query_tab)

        ontology_load_group = QGroupBox("Loaded Ontology")
        ont_load_layout = QHBoxLayout(ontology_load_group)
        self.ontology_label = QLabel("No ontology loaded.")
        ont_load_layout.addWidget(self.ontology_label)
        load_ont_btn = QPushButton("Load ontology file")
        load_ont_btn.clicked.connect(self.load_ontology)
        ont_load_layout.addWidget(load_ont_btn)
        self.validate_loaded_ont_btn = QPushButton("Validate loaded ontology")
        self.validate_loaded_ont_btn.clicked.connect(self.validate_loaded_ontology)
        ont_load_layout.addWidget(self.validate_loaded_ont_btn)
        query_layout.addWidget(ontology_load_group)

        symptoms_group = QGroupBox("Patient Symptoms")
        sym_layout = QVBoxLayout(symptoms_group)
        self.symptoms_edit = QTextEdit()
        self.symptoms_edit.setPlaceholderText("Describe patient symptoms...")
        sym_layout.addWidget(self.symptoms_edit)
        query_layout.addWidget(symptoms_group)

        self.query_btn = QPushButton("Get Diagnosis")
        self.query_btn.clicked.connect(self.start_query)
        self.query_btn.setEnabled(False)
        query_layout.addWidget(self.query_btn)

        self.query_progress = QProgressBar()
        self.query_progress.setRange(0, 0)
        self.query_progress.hide()
        query_layout.addWidget(self.query_progress)

        results_group = QGroupBox("Diagnoses (ordered by probability)")
        results_layout = QVBoxLayout(results_group)
        self.results_list = QListWidget()
        results_layout.addWidget(self.results_list)
        query_layout.addWidget(results_group)

        tabs.addTab(query_tab, "2. Diagnose")

        # --- Tab 3: Graph Visualization ---
        graph_tab = QWidget()
        graph_layout = QVBoxLayout(graph_tab)
        graph_controls = QHBoxLayout()
        self.load_graph_btn = QPushButton("Load ontology for graph")
        self.load_graph_btn.clicked.connect(self.load_ontology_for_graph)
        self.refresh_graph_btn = QPushButton("Refresh graph")
        self.refresh_graph_btn.clicked.connect(self.refresh_graph)
        graph_controls.addWidget(self.load_graph_btn)
        graph_controls.addWidget(self.refresh_graph_btn)
        graph_layout.addLayout(graph_controls)

        self.graph_view = QWebEngineView()
        graph_layout.addWidget(self.graph_view)
        tabs.addTab(graph_tab, "3. Graph Visualization")

        # --- Tab 4: Settings ---
        settings_tab = QWidget()
        settings_layout = QVBoxLayout(settings_tab)
        settings_layout.addWidget(QLabel(f"Current LLM provider: {settings.llm_provider}"))
        settings_layout.addWidget(QLabel("To change, edit .env or environment variables."))
        settings_layout.addStretch()
        tabs.addTab(settings_tab, "Settings")

        # Disable save/validate until generation
        self.save_rdf_btn.setEnabled(False)
        self.validate_rdf_btn.setEnabled(False)

    # ========== Helper methods ==========
    def toggle_pdf_check(self):
        if self.pdf_checkbox.isChecked():
            self.pdf_checkbox.setText("Treat as PDF (checked)")
        else:
            self.pdf_checkbox.setText("Treat as text file")

    def browse_file(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Select Clinical Guideline", "",
                                                   "PDF files (*.pdf);;Text files (*.txt);;All files (*.*)")
        if file_path:
            self.file_path_edit.setText(file_path)
            if file_path.lower().endswith('.pdf'):
                self.pdf_checkbox.setChecked(True)
                self.pdf_checkbox.setText("Treat as PDF (checked)")
            else:
                self.pdf_checkbox.setChecked(False)
                self.pdf_checkbox.setText("Treat as text file")

    def add_external_ontology(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Add external ontology (RDF/Turtle)", "",
                                                "RDF files (*.ttl *.rdf);;All files (*.*)")
        for f in files:
            path = Path(f)
            if path not in self.external_ontologies:
                self.external_ontologies.append(path)
                self.ext_list.addItem(str(path.name))

    def remove_external_ontology(self):
        for item in self.ext_list.selectedItems():
            idx = self.ext_list.row(item)
            self.ext_list.takeItem(idx)
            del self.external_ontologies[idx]

    def start_build(self):
        if not self.file_path_edit.text():
            QMessageBox.warning(self, "Error", "Please select a document first.")
            return
        file_path = self.file_path_edit.text()
        is_pdf = self.pdf_checkbox.isChecked()
        external_files = self.external_ontologies.copy()
        auto_validate = self.auto_validate_cb.isChecked()
        max_retries = 3 if auto_validate else 1

        self.build_btn.setEnabled(False)
        self.build_progress.show()
        self.build_status.setText("Generating ontology...")
        self.rdf_text_edit.clear()
        self.save_rdf_btn.setEnabled(False)
        self.validate_rdf_btn.setEnabled(False)

        self.build_thread = BuildOntologyThread(file_path, is_pdf, external_files, auto_validate, max_retries)
        self.build_thread.finished_signal.connect(self.on_build_finished)
        self.build_thread.progress_signal.connect(self.build_status.setText)
        self.build_thread.start()

    def on_build_finished(self, result):
        self.build_progress.hide()
        self.build_btn.setEnabled(True)
        if isinstance(result, Exception):
            QMessageBox.critical(self, "Generation Failed", str(result))
            self.build_status.setText("Failed")
            return
        rdf_string, output_path = str(result)
        self.current_rdf_string = rdf_string
        self.current_ontology_path = output_path
        self.rdf_text_edit.setPlainText(rdf_string)
        self.save_rdf_btn.setEnabled(True)
        self.validate_rdf_btn.setEnabled(True)
        self.build_status.setText(f"Ontology saved to {output_path}")
        # Also update query tab label
        self.ontology_label.setText(f"Loaded: {output_path.name}")
        self.query_btn.setEnabled(True)

    def save_rdf_to_file(self):
        if not self.current_rdf_string:
            QMessageBox.warning(self, "Warning", "No RDF to save.")
            return
        file_path, _ = QFileDialog.getSaveFileName(self, "Save RDF ontology",
                                                   str(settings.ontology_dir / "ontology.ttl"),
                                                   "Turtle files (*.ttl);;All files (*.*)")
        if file_path:
            Path(file_path).write_text(self.current_rdf_string, encoding='utf-8')
            QMessageBox.information(self, "Saved", f"Ontology saved to {file_path}")

    def validate_current_rdf(self):
        if not self.current_rdf_string:
            QMessageBox.warning(self, "Warning", "No RDF to validate.")
            return
        from rdf_utils import RdfValidator, RdfStore
        valid, err = RdfValidator.validate_syntax(self.current_rdf_string)
        if not valid:
            QMessageBox.critical(self, "Validation Failed", f"Syntax error:\n{err}")
            return
        # Also try to load into store and check integrity
        store = RdfStore()
        try:
            store.load_string(self.current_rdf_string)
            valid_int, int_err = RdfValidator.validate_integrity(store.graph)
            if valid_int:
                QMessageBox.information(self, "Validation", "RDF syntax is valid and integrity checks passed.")
            else:
                QMessageBox.warning(self, "Integrity Issue", f"Syntax ok, but integrity warning:\n{int_err}")
        except Exception as e:
            QMessageBox.critical(self, "Load Error", f"RDF syntax ok but cannot load: {e}")

    def load_ontology(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Load existing ontology", str(settings.ontology_dir),
                                                   "Turtle files (*.ttl);;RDF files (*.rdf)")
        if file_path:
            self.current_ontology_path = Path(file_path)
            # Optionally load its string for display
            try:
                self.current_rdf_string = self.current_ontology_path.read_text(encoding='utf-8')
                self.rdf_text_edit.setPlainText(self.current_rdf_string)
            except:
                pass
            self.ontology_label.setText(f"Loaded: {self.current_ontology_path.name}")
            self.query_btn.setEnabled(True)

    def validate_loaded_ontology(self):
        if not self.current_ontology_path or not self.current_ontology_path.exists():
            QMessageBox.warning(self, "Warning", "No ontology loaded.")
            return
        from rdf_utils import RdfValidator, RdfStore
        store = RdfStore()
        try:
            store.load_file(self.current_ontology_path)
            valid_int, int_err = RdfValidator.validate_integrity(store.graph)
            if valid_int:
                QMessageBox.information(self, "Validation", "Loaded ontology is valid.")
            else:
                QMessageBox.warning(self, "Integrity Issue", f"Integrity warning:\n{int_err}")
        except Exception as e:
            QMessageBox.critical(self, "Load Error", f"Cannot load ontology: {e}")

    def start_query(self):
        if not self.current_ontology_path:
            QMessageBox.warning(self, "Error", "Please build or load an ontology first.")
            return
        symptoms = self.symptoms_edit.toPlainText().strip()
        if not symptoms:
            QMessageBox.warning(self, "Error", "Please enter patient symptoms.")
            return

        self.query_btn.setEnabled(False)
        self.query_progress.show()
        self.results_list.clear()

        self.query_thread = QueryThread(self.current_ontology_path, symptoms)
        self.query_thread.finished_signal.connect(self.on_query_finished)
        self.query_thread.progress_signal.connect(lambda msg: self.ontology_label.setText(msg))
        self.query_thread.start()

    def on_query_finished(self, result):
        self.query_progress.hide()
        self.query_btn.setEnabled(True)
        if isinstance(result, Exception):
            QMessageBox.critical(self, "Query Failed", str(result))
            return
        if not result:
            self.results_list.addItem("No diagnoses found.")
            return
        self.results_list.clear()
        for item in result:
            text = f"{item['diagnosis']} - Score: {item['score']:.2f}" if isinstance(item['score'], float) else f"{item['diagnosis']} - Score: {item['score']}"
            self.results_list.addItem(text)

    def load_ontology_for_graph(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Load ontology for visualization", str(settings.ontology_dir),
                                                   "Turtle files (*.ttl);;RDF files (*.rdf)")
        if file_path:
            self.current_ontology_path = file_path
            self.refresh_graph(file_path)

    def refresh_graph(self, ontology_path=None):
        path = ontology_path or self.current_ontology_path
        if not path:
            QMessageBox.warning(self, "Warning", "No ontology loaded for graph.")
            return
        try:
            from graph_visualizer import GraphVisualizer
            html_path = GraphVisualizer.generate_graph_html(str(path))
            self.graph_view = QWebEngineView()
            settings = self.graph_view.settings()
            settings.setAttribute(settings.WebAttribute.JavascriptEnabled, True)
            settings.setAttribute(settings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
            settings.setAttribute(settings.WebAttribute.LocalStorageEnabled, True)
            settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
            settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
            settings.setAttribute(QWebEngineSettings.WebAttribute.AllowRunningInsecureContent, True)
            # Также можно отключить проверку смешанного содержимого
            profile = QWebEngineProfile.defaultProfile()
            profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.DiskHttpCache)
            url = QUrl.fromLocalFile(os.path.abspath(html_path))
            logger.info(f"Graph creaed at {url}")
            with open(html_path, "r", encoding="utf-8") as file:
                html_string = file.read()
            self.graph_view.setHtml(html_string)
        except Exception as e:
            QMessageBox.critical(self, "Graph Error", f"Failed to generate graph: {e}")
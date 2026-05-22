import rdflib
from pyvis.network import Network
from pathlib import Path
import tempfile
import webbrowser
from loguru import logger
import pkg_resources


class GraphVisualizer:
    @staticmethod
    def _get_vis_js() -> str:
        try:
            # Ищем файл vis.js в pyvis/templates/lib
            vis_path = pkg_resources.resource_filename('pyvis', 'templates/lib/vis.js')
            with open(vis_path, 'r', encoding='utf-8') as f:
                return f.read()
        except Exception:
            # fallback: скачать из CDN и сохранить локально?
            # Но мы можем использовать встроенную строку (неэффективно)
            # Вместо этого выбросим ошибку
            raise RuntimeError("Cannot find vis.js in pyvis package. Reinstall pyvis.")
    @staticmethod
    def generate_graph_html(rdf_path: str, output_html: Path = None) -> Path:
        g = rdflib.Graph()
        g.parse(rdf_path, format="turtle")
        net = Network(height="750px", width="100%", directed=True)
        # ... добавление узлов и рёбер ...
        net.set_options("""{ "physics": {"enabled": true}}""")
        
        if output_html is None:
            safe_name = f"rdf_graph_{abs(hash(rdf_path))}.html"
            output_html = Path(tempfile.gettempdir()) / safe_name
        
        # Сохраняем через pyvis
        net.save_graph(str(output_html))
        
        # Теперь прочитаем HTML и вставим vis.js как inline
        html_content = output_html.read_text(encoding='utf-8')
        
        # Получаем vis.js
        #vis_js_code = GraphVisualizer._get_vis_js()
        
        # Находим тег <script src="...vis.js"></script> и заменяем на inline
        import re
        # Удаляем существующий внешний скрипт
        #html_content = re.sub(r'<script\s+.*?src=".*?vis(?:\.min)?\.js.*?"></script>', '', html_content)
        # Вставляем inline скрипт перед закрывающим </body>
        #inline_script = f'<script>\n{vis_js_code}\n</script>'
        html_content = html_content.replace('<head>', '<head>\n <meta http-equiv="Content-Security-Policy" content="default-src * \'unsafe-inline\' \'unsafe-eval\'; script-src * \'unsafe-inline\' \'unsafe-equal\' \'unsafe-eval\'; style-src * \'unsafe-inline\';">\n')
        
        # Также нужно встроить CSS? Обычно vis.css тоже требуется
        """
        vis_css = None
        try:
            css_path = pkg_resources.resource_filename('pyvis', 'templates/lib/vis.css')
            with open(css_path, 'r', encoding='utf-8') as f:
                vis_css = f.read()
        except:
            pass
        if vis_css:
            html_content = html_content.replace('</head>', f'<style>\n{vis_css}\n</style>\n</head>')
        """
        output_html.write_text(html_content, encoding='utf-8')
        return output_html
    
import os
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
ThreadingHTTPServer(('0.0.0.0', int(os.environ.get('PORT', '10000'))), SimpleHTTPRequestHandler).serve_forever()

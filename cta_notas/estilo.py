"""CSS da página. Sem JavaScript e sem recursos externos (ver CSP em web.py).

A área de arrastar é o próprio campo de arquivo, ampliado: o navegador já
aceita soltar o arquivo sobre ele.
"""

ESTILO = """
*{box-sizing:border-box}
body{font-family:Segoe UI,Arial,sans-serif;margin:0;background:#f3f5f9;color:#1d2433;line-height:1.45}
header{background:#14335c;color:#fff;padding:10px 16px}
header div{max-width:960px;margin:0 auto;display:flex;flex-wrap:wrap;gap:12px;align-items:center}
header h1{font-size:20px;margin:0;margin-right:auto}
header button{background:transparent;border-color:#8ea6c8;color:#fff;padding:4px 12px}
main{max-width:960px;margin:0 auto;padding:16px}
footer{max-width:960px;margin:0 auto;padding:0 16px 24px;font-size:13px;color:#5b6579}
h2{font-size:20px;margin:16px 0 8px}
h3{font-size:16px;margin:0 0 10px}
a{color:#1b5fbd}
.cartao{background:#fff;border:1px solid #dde2ec;border-radius:10px;padding:18px;margin:0 0 16px}
.estreito{max-width:420px;margin:0 auto 16px}
.suave{color:#5b6579;font-size:14px}
.passos{display:flex;flex-wrap:wrap;gap:6px;list-style:none;padding:0;margin:0 0 16px;font-size:14px}
.passos li{padding:5px 12px;border-radius:20px;background:#e4e8f0;color:#5b6579}
.passos li.feito{background:#d8efdf;color:#1c6b38}
.passos li.atual{background:#1b5fbd;color:#fff;font-weight:600}
.erro,.aviso,.ok{border:1px solid;border-radius:8px;padding:10px 14px;margin:0 0 14px}
.erro{background:#fdeaea;border-color:#e6a3a3}
.aviso{background:#fff6d6;border-color:#e3c366}
.ok{background:#e5f5ea;border-color:#93cda6}
.rolagem{overflow-x:auto;margin-bottom:12px}
table{border-collapse:collapse;width:100%;margin:0 0 4px;background:#fff;font-size:14px}
th,td{border-bottom:1px solid #e3e7ef;padding:7px 9px;text-align:left;vertical-align:top}
th{background:#eef1f8;font-weight:600}
td.muda{background:#fff6d6}
td.erro{border:1px solid #e6a3a3;margin:0}
.antes{color:#7a8398}
button{font:inherit;padding:7px 16px;border-radius:7px;border:1px solid #b8c1d3;background:#fff;color:#1d2433;cursor:pointer}
button:hover{filter:brightness(.95)}
button.principal,form.principal button{background:#1b5fbd;border-color:#1b5fbd;color:#fff;font-weight:600}
form.gravar button{background:#a8321f;border-color:#a8321f;color:#fff;font-weight:600}
form.linha{display:inline}
input,select{font:inherit}
select{padding:5px;max-width:100%}
input[type=text],input:not([type]),input[type=password],input[type=date]{display:block;width:100%;padding:8px;margin:4px 0 12px;border:1px solid #b8c1d3;border-radius:7px}
fieldset{border:0;padding:0;margin:0 0 18px}
legend{font-weight:600;margin-bottom:8px;padding:0}
.opcoes{display:flex;flex-wrap:wrap;gap:8px}
.opcoes label{display:flex;gap:8px;align-items:center;border:1px solid #c9d1e0;border-radius:8px;padding:8px 12px;cursor:pointer;background:#fff}
.opcoes label:hover{border-color:#1b5fbd}
input[type=file]{display:block;width:100%;padding:44px 20px;border:2px dashed #7e9ccc;border-radius:12px;background:#f5f8fe;text-align:center;cursor:pointer}
input[type=file]:hover,input[type=file]:focus{border-color:#1b5fbd;background:#eaf1fd}
input[type=file]::file-selector-button{font:inherit;padding:7px 16px;margin-right:12px;border-radius:7px;border:1px solid #1b5fbd;background:#1b5fbd;color:#fff;cursor:pointer}
.campos{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin-bottom:14px}
.campos select{display:block;width:100%;margin-top:4px}
summary{cursor:pointer;font-weight:600}
details[open] summary{margin-bottom:10px}
"""

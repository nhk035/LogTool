# log_tool.py
import os
import re
from fastapi import FastAPI, Query, Request
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse
import uvicorn

app = FastAPI()

# 内嵌的 HTML 前端代码
HTML_CONTENT = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <title>大文件日志筛选工具</title>
    <style>
        body { font-family: 'Segoe UI', Arial, sans-serif; margin: 20px; background-color: #f0f2f5; color: #333; }
        .container { display: flex; flex-direction: column; gap: 15px; max-width: 1000px; margin: auto; }
        .panel { background: #fff; padding: 20px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }
        h2 { margin-top: 0; border-bottom: 1px solid #eee; padding-bottom: 10px; color: #444; }
        label { font-weight: 600; color: #555; }
        input[type="text"], textarea, select { width: 100%; padding: 8px; margin-top: 5px; border: 1px solid #ccc; border-radius: 4px; box-sizing: border-box; }
        textarea { font-family: monospace; resize: vertical; }
        .btn { padding: 8px 18px; color: white; border: none; border-radius: 4px; cursor: pointer; font-weight: bold; transition: 0.2s; }
        .btn-green { background: #28a745; } .btn-green:hover { background: #218838; }
        .btn-blue { background: #007bff; } .btn-blue:hover { background: #0069d9; }
        .btn-red { background: #dc3545; } .btn-red:hover { background: #c82333; }
        .row { display: flex; gap: 15px; align-items: flex-end; }
        .row > div { flex: 1; }
        .radio-group { margin-bottom: 15px; }
        .radio-item { margin-right: 20px; display: inline-block; }
        #fileListContainer { max-height: 200px; overflow-y: auto; border: 1px solid #eee; margin-top: 15px; padding: 10px; background: #fafafa; display: none; }
        .file-item { padding: 3px 0; display: flex; align-items: center; gap: 8px; }
        #statusMsg { margin-top: 12px; font-weight: bold; font-size: 14px; }
        #results { max-height: 60vh; overflow-y: scroll; border: 1px solid #ddd; padding: 10px; background: #1e1e1e; color: #d4d4d4; font-family: 'Consolas', monospace; font-size: 12px; border-radius: 4px; }
        .log-line { white-space: pre-wrap; word-break: break-all; border-bottom: 1px dashed #333; padding: 2px 0; }
        .search-status { font-weight: bold; color: #007bff; margin-bottom: 10px; display: flex; justify-content: space-between; }
        .spinner { border: 3px solid #f3f3f3; border-top: 3px solid #3498db; border-radius: 50%; width: 15px; height: 15px; animation: spin 1s linear infinite; display: inline-block; margin-right: 5px; }
        @keyframes spin { 0% { transform: rotate(0deg); } 100% { transform: rotate(360deg); } }
    </style>
</head>
<body>
    <div class="container">
        <!-- 文件选择区 -->
        <div class="panel">
            <h2>1. 选择日志来源</h2>
            <div class="radio-group">
                <label class="radio-item"><input type="radio" name="sourceMode" value="dir" checked onchange="toggleMode()"> 扫描文件夹路径</label>
                <label class="radio-item"><input type="radio" name="sourceMode" value="file" onchange="toggleMode()"> 直接指定文件路径(多个文件换行)</label>
            </div>

            <!-- 模式1：文件夹 -->
            <div id="dirModeBox">
                <label>输入文件夹绝对路径 (例如: C:/logs 或 /var/log/myapp)</label>
                <div class="row" style="margin-top:5px;">
                    <div><input type="text" id="folderPath" placeholder="粘贴你的文件夹路径"></div>
                    <div style="flex:0 0 100px;"><button class="btn btn-blue" style="width:100%;" onclick="loadFiles()">扫描路径</button></div>
                </div>
            </div>

            <!-- 模式2：指定文件 -->
            <div id="fileModeBox" style="display:none;">
                <label>输入文件绝对路径 (每行一个文件路径)</label>
                <textarea id="filePathsText" rows="4" placeholder="例如:&#10;C:/logs/app.log&#10;D:/serverlogs/error.log"></textarea>
                <div style="margin-top:5px;"><button class="btn btn-blue" onclick="addFiles()">校验并加载路径</button></div>
            </div>

            <div id="statusMsg"></div>
            <div id="fileListContainer"></div>
        </div>

        <!-- 筛选条件区 -->
        <div class="panel">
            <h2>2. 设置筛选条件</h2>
            <div class="row" style="margin-bottom:15px;">
                <div>
                    <label>包含关键字 (正选，多个用逗号分隔，代表同时包含)</label>
                    <input type="text" id="includeKeywords" placeholder="例如: ERROR,Timeout">
                </div>
                <div>
                    <label>排除关键字 (反选，匹配任意一个则排除)</label>
                    <input type="text" id="excludeKeywords" placeholder="例如: DEBUG,Ping">
                </div>
            </div>
            <div class="row">
                <div>
                    <label>匹配模式</label>
                    <select id="useRegex">
                        <option value="false">普通文本包含匹配</option>
                        <option value="true">正则表达式匹配</option>
                    </select>
                </div>
                <div style="flex:0 0 200px;">
                    <button class="btn btn-green" style="width:100%;" id="searchBtn" onclick="startSearch()" disabled>开始筛选</button>
                </div>
                <div style="flex:0 0 100px;">
                    <button class="btn btn-red" style="width:100%;" onclick="stopSearch()">停止</button>
                </div>
            </div>
        </div>

        <!-- 结果显示区 -->
        <div class="panel">
            <h2>3. 筛选结果</h2>
            <div class="search-status">
                <span id="statusText">等待操作...</span>
                <span><button class="btn" style="background:#6c757d; padding:4px 10px; font-size:12px;" onclick="document.getElementById('results').innerHTML='';">清空显示</button></span>
            </div>
            <div id="results"></div>
        </div>
    </div>

    <script>
        let eventSource = null;

        function toggleMode() {
            const mode = document.querySelector('input[name="sourceMode"]:checked').value;
            document.getElementById('dirModeBox').style.display = mode === 'dir' ? 'block' : 'none';
            document.getElementById('fileModeBox').style.display = mode === 'file' ? 'block' : 'none';
            document.getElementById('statusMsg').innerText = '';
            document.getElementById('fileListContainer').style.display = 'none';
            document.getElementById('searchBtn').disabled = true;
        }

        function setStatus(text, color) {
            const status = document.getElementById('statusMsg');
            status.innerText = text;
            status.style.color = color;
        }

        function renderFileList(data) {
            const container = document.getElementById('fileListContainer');
            container.innerHTML = '';
            let totalSize = 0;
            
            if (data.files.length === 0) {
                container.style.display = 'none';
                setStatus('未找到任何有效文件！', 'red');
                document.getElementById('searchBtn').disabled = true;
                return;
            }

            container.style.display = 'block';
            data.files.forEach(file => {
                totalSize += file.size;
                const div = document.createElement('div');
                div.className = 'file-item';
                const cb = document.createElement('input');
                cb.type = 'checkbox';
                cb.checked = true;
                cb.setAttribute('filepath', file.path);
                
                let sizeMb = (file.size / 1048576).toFixed(2);
                let color = file.size > 500 * 1048576 ? 'red' : 'inherit';
                cb.style.accentColor = color;
                
                div.appendChild(cb);
                const label = document.createElement('span');
                label.style.color = color;
                label.innerText = `${file.name} (${sizeMb} MB)`;
                div.appendChild(label);
                container.appendChild(div);
            });

            let statusText = `成功加载 ${data.files.length} 个文件，总计 ${(totalSize / 1048576).toFixed(2)} MB。`;
            if (data.invalid_count > 0) {
                statusText += ` (自动忽略了 ${data.invalid_count} 个无效路径)`;
                setStatus(statusText, 'orange');
            } else {
                setStatus(statusText, 'green');
            }
            document.getElementById('searchBtn').disabled = false;
        }

        function loadFiles() {
            const path = document.getElementById('folderPath').value.trim();
            if (!path) { setStatus('请输入文件夹路径！', 'red'); return; }
            
            setStatus('正在扫描路径...', 'blue');
            fetch('/api/scan_dir?path=' + encodeURIComponent(path))
                .then(res => {
                    if (!res.ok) return res.json().then(err => Promise.reject(err.error));
                    return res.json();
                })
                .then(data => renderFileList(data))
                .catch(err => {
                    setStatus('扫描失败：' + err, 'red');
                    document.getElementById('fileListContainer').style.display = 'none';
                });
        }

        function addFiles() {
            const pathsText = document.getElementById('filePathsText').value.trim();
            if (!pathsText) { setStatus('请输入文件路径！', 'red'); return; }
            
            setStatus('正在校验文件路径...', 'blue');
            fetch('/api/check_files', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ paths: pathsText })
            })
            .then(res => res.json())
            .then(data => renderFileList(data))
            .catch(err => setStatus('校验失败：' + err, 'red'));
        }

        function startSearch() {
            const includes = document.getElementById('includeKeywords').value;
            const excludes = document.getElementById('excludeKeywords').value;
            const useRegex = document.getElementById('useRegex').value;
            
            const checkboxes = document.querySelectorAll('#fileListContainer input[type="checkbox"]');
            let selectedFiles = [];
            checkboxes.forEach(cb => { if (cb.checked) selectedFiles.push(cb.getAttribute('filepath')); });

            if (selectedFiles.length === 0) { alert("请至少保留一个选中的文件"); return; }

            document.getElementById('results').innerHTML = '';
            const status = document.getElementById('statusText');
            status.innerHTML = '<span class="spinner"></span> 正在准备读取和流式匹配...';
            
            if (eventSource) eventSource.close();

            const params = new URLSearchParams({
                includes: includes, excludes: excludes, useRegex: useRegex, files: selectedFiles.join(',')
            });

            eventSource = new EventSource('/api/search?' + params.toString());
            let count = 0;
            const resultsDiv = document.getElementById('results');

            eventSource.onmessage = function(event) {
                if (event.data === '__DONE__') {
                    eventSource.close();
                    status.innerHTML = `搜索完成！共找到 <b style="color:green">${count}</b> 条记录。`;
                    return;
                }
                if (event.data.startsWith('__STATUS__')) {
                    status.innerHTML = '<span class="spinner"></span> ' + event.data.replace('__STATUS__', '');
                    return;
                }

                count++;
                const div = document.createElement('div');
                div.className = 'log-line';
                div.innerText = event.data;
                resultsDiv.appendChild(div);

                if (count > 10000) {
                    if (count === 10001) {
                        const warn = document.createElement('div');
                        warn.className = 'log-line'; warn.style.color = 'yellow';
                        warn.innerText = '... 匹配结果超过 10000 条，为保护浏览器，后台继续统计但不再前端渲染 ...';
                        resultsDiv.appendChild(warn);
                    }
                } else {
                    resultsDiv.scrollTop = resultsDiv.scrollHeight;
                }
            };
            eventSource.onerror = function() {
                status.innerHTML = "搜索中断或发生网络错误。";
                eventSource.close();
            };
        }

        function stopSearch() {
            if (eventSource) {
                eventSource.close();
                document.getElementById('statusText').innerHTML = "用户手动停止搜索。";
            }
        }
    </script>
</body>
</html>
"""

@app.get("/", response_class=HTMLResponse)
async def read_root():
    return HTML_CONTENT

@app.get("/api/scan_dir")
async def scan_dir(path: str = Query(...)):
    if not os.path.exists(path):
        return JSONResponse({"error": "路径不存在，请检查拼写"}, status_code=400)
    
    if os.path.isfile(path):
        return {"files": [{"name": os.path.basename(path), "path": path, "size": os.path.getsize(path)}], "invalid_count": 0}
        
    if not os.path.isdir(path):
        return JSONResponse({"error": "路径既不是文件也不是文件夹"}, status_code=400)
    
    files = []
    for root, _, filenames in os.walk(path):
        for filename in filenames:
            file_path = os.path.join(root, filename)
            if not filename.endswith(('.zip', '.gz', '.tar', '.exe', '.dll')):
                files.append({
                    "name": os.path.relpath(file_path, path), # 显示相对路径更整洁
                    "path": file_path,
                    "size": os.path.getsize(file_path)
                })
    return {"files": files, "invalid_count": 0}

@app.post("/api/check_files")
async def check_files(payload: dict):
    paths_text = payload.get("paths", "")
    paths = paths_text.splitlines()
    
    files = []
    invalid_count = 0
    for p in paths:
        p = p.strip()
        if not p: continue
        if os.path.isfile(p):
            files.append({"name": os.path.basename(p), "path": p, "size": os.path.getsize(p)})
        else:
            invalid_count += 1
            
    return {"files": files, "invalid_count": invalid_count}

@app.get("/api/search")
async def search_logs(request: Request, files: str = Query(...), includes: str = Query(""), excludes: str = Query(""), useRegex: str = Query("false")):
    
    file_list = files.split(',')
    inc_list = [k.strip() for k in includes.split(',') if k.strip()]
    exc_list = [k.strip() for k in excludes.split(',') if k.strip()]
    is_regex = useRegex.lower() == "true"

    if is_regex:
        inc_patterns = [re.compile(k) for k in inc_list]
        exc_patterns = [re.compile(k) for k in exc_list]
    else:
        inc_patterns = inc_list
        exc_patterns = exc_list

    async def event_generator():
        total_count = 0
        match_count = 0
        displayed_count = 0
        display_limit = 10000

        yield f"data: __STATUS__准备读取文件...{chr(10)}{chr(10)}"
        
        for file_path in file_list:
            if total_count > 0:
                yield f"data: __STATUS__当前匹配 {match_count} 条。开始读取: {os.path.basename(file_path)} ...{chr(10)}{chr(10)}"
            
            try:
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    for line in f:
                        total_count += 1
                        if await request.is_disconnected(): return

                        inc_match = all(p.search(line) if is_regex else (p in line) for p in inc_patterns) if inc_patterns else True
                        exc_match = any(p.search(line) if is_regex else (p in line) for p in exc_patterns) if exc_patterns else False

                        if inc_match and not exc_match:
                            match_count += 1
                            if displayed_count < display_limit:
                                displayed_count += 1
                                yield f"data: [{os.path.basename(file_path)}] {line.strip()}{chr(10)}{chr(10)}"
            except Exception as e:
                yield f"data: __STATUS__读取 {file_path} 失败: {str(e)}{chr(10)}{chr(10)}"

        yield f"data: __DONE__{chr(10)}{chr(10)}"

    return StreamingResponse(event_generator(), media_type="text/event-stream")

if __name__ == "__main__":
    print("日志工具已启动，请在浏览器访问: http://127.0.0.1:8000")
    uvicorn.run(app, host="0.0.0.0", port=8000)

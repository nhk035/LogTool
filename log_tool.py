# log_tool.py
import os
import re
import json
import asyncio
from fastapi import FastAPI, Query, Request
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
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
        body { font-family: Arial, sans-serif; margin: 20px; background-color: #f4f4f9; }
        .container { display: flex; flex-direction: column; gap: 15px; }
        .panel { background: #fff; padding: 15px; border-radius: 8px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); }
        input[type="text"], select { width: 100%; padding: 8px; margin-top: 5px; border: 1px solid #ccc; border-radius: 4px; }
        .row { display: flex; gap: 10px; align-items: center; }
        .row > div { flex: 1; }
        button { padding: 8px 15px; background: #28a745; color: white; border: none; border-radius: 4px; cursor: pointer; font-weight: bold; }
        button:hover { background: #218838; }
        button:disabled { background: #6c757d; }
        #fileListContainer { max-height: 150px; overflow-y: auto; border: 1px solid #eee; padding: 5px; display: none; }
        .file-item { padding: 2px 0; }
        #results { max-height: 70vh; overflow-y: scroll; border: 1px solid #ddd; padding: 10px; background: #1e1e1e; color: #d4d4d4; font-family: monospace; font-size: 12px; border-radius: 4px; }
        .log-line { white-space: pre-wrap; word-break: break-all; border-bottom: 1px solid #333; padding: 2px 0; }
        .status { font-weight: bold; color: #007bff; }
    </style>
</head>
<body>
    <div class="container">
        <div class="panel">
            <h2>1. 指定日志路径并加载</h2>
            <input type="text" id="folderPath" placeholder="例如: C:/logs 或者 /var/log" value="./">
            <div style="margin-top:10px;">
                <button onclick="loadFiles()">扫描日志文件</button>
            </div>
            <div id="fileListContainer" style="margin-top:10px;"></div>
        </div>

        <div class="panel">
            <h2>2. 筛选条件设置</h2>
            <div class="row">
                <div>
                    <label>包含关键字 (正选，逗号分隔代表AND)</label>
                    <input type="text" id="includeKeywords" placeholder="例如: ERROR,Timeout">
                </div>
                <div>
                    <label>排除关键字 (反选，逗号分隔代表AND)</label>
                    <input type="text" id="excludeKeywords" placeholder="例如: DEBUG,Ping">
                </div>
            </div>
            <div class="row" style="margin-top:10px;">
                <div>
                    <label>是否开启正则匹配</label>
                    <select id="useRegex">
                        <option value="false">否 (普通文本包含)</option>
                        <option value="true">是 (正则表达式)</option>
                    </select>
                </div>
                <div style="display:flex;align-items:flex-end;">
                    <button id="searchBtn" onclick="startSearch()" disabled>开始筛选</button>
                    <button onclick="stopSearch()" style="background:#dc3545; margin-left:10px;">停止</button>
                </div>
            </div>
        </div>

        <div class="panel">
            <h2>3. 筛选结果</h2>
            <div class="status" id="statusText">请扫描文件并开始筛选...</div>
            <div id="results"></div>
        </div>
    </div>

    let selectedFiles = [];
    let eventSource = null;

    function loadFiles() {
        const path = document.getElementById('folderPath').value;
        fetch('/api/files?path=' + encodeURIComponent(path))
            .then(res => res.json())
            .then(data => {
                const container = document.getElementById('fileListContainer');
                container.innerHTML = '';
                container.style.display = 'block';
                selectedFiles = [];
                
                if (data.files.length === 0) {
                    container.innerHTML = '<div>未找到文件</div>';
                    return;
                }

                data.files.forEach(file => {
                    const div = document.createElement('div');
                    div.className = 'file-item';
                    div.innerHTML = `<input type="checkbox" checked onchange="toggleFile('${file.path}')" ${file.size > 500 * 1024 * 1024 ? 'style="accent-color:red;"' : ''}> ${file.name} (${(file.size/1024/1024).toFixed(2)} MB)`;
                    container.appendChild(div);
                    selectedFiles.push(file.path);
                });
                document.getElementById('searchBtn').disabled = false;
            });
    }

    function toggleFile(path) {
        // 由于单引号路径问题，这里简单处理，实际使用可以通过data属性
    }

    function startSearch() {
        const includes = document.getElementById('includeKeywords').value;
        const excludes = document.getElementById('excludeKeywords').value;
        const useRegex = document.getElementById('useRegex').value;
        
        // 获取选中的文件
        const checkboxes = document.querySelectorAll('#fileListContainer input[type="checkbox"]');
        selectedFiles = [];
        checkboxes.forEach(cb => {
            if(cb.checked) selectedFiles.push(cb.getAttribute('filepath')); // 见下方修改
        });

        if(selectedFiles.length === 0) {
            alert("请至少选择一个文件");
            return;
        }

        document.getElementById('results').innerHTML = '';
        const status = document.getElementById('statusText');
        status.innerText = "开始搜索... (大文件读取较慢，请耐心等待)";

        if (eventSource) eventSource.close();

        const params = new URLSearchParams({
            includes: includes,
            excludes: excludes,
            useRegex: useRegex,
            files: selectedFiles.join(',')
        });

        eventSource = new EventSource('/api/search?' + params.toString());
        let count = 0;
        const resultsDiv = document.getElementById('results');

        eventSource.onmessage = function(event) {
            if (event.data === '__DONE__') {
                eventSource.close();
                status.innerText = `搜索完成！共找到 ${count} 条记录。`;
                return;
            }
            
            if (event.data.startsWith('__STATUS__')) {
                status.innerText = event.data.replace('__STATUS__', '');
                return;
            }

            count++;
            const div = document.createElement('div');
            div.className = 'log-line';
            div.innerText = event.data; // 防止XSS并直接显示文本
            resultsDiv.appendChild(div);

            // 性能优化：超过1万条只渲染前面的，避免浏览器崩溃
            if (count > 10000) {
                if (count === 10001) {
                    const warn = document.createElement('div');
                    warn.className = 'log-line';
                    warn.style.color = 'yellow';
                    warn.innerText = '... 匹配结果超过 10000 条，为防止浏览器卡死，后续结果仅后台统计不显示在前端 ...';
                    resultsDiv.appendChild(warn);
                }
            } else {
                // 自动滚动到底部
                resultsDiv.scrollTop = resultsDiv.scrollHeight;
            }
        };

        eventSource.onerror = function() {
            status.innerText = "搜索中断或发生错误。";
            eventSource.close();
        };
    }

    function stopSearch() {
        if (eventSource) {
            eventSource.close();
            document.getElementById('statusText').innerText = "用户手动停止搜索。";
        }
    }

    // 修补一下 loadFiles 里的路径绑定
    // 覆盖原来的 loadFiles 以兼容 filepath 属性
    window.loadFiles = function() {
        const path = document.getElementById('folderPath').value;
        fetch('/api/files?path=' + encodeURIComponent(path))
            .then(res => res.json())
            .then(data => {
                const container = document.getElementById('fileListContainer');
                container.innerHTML = '';
                container.style.display = 'block';
                selectedFiles = [];
                
                if (data.files.length === 0) { container.innerHTML = '<div>未找到文件</div>'; return; }

                data.files.forEach(file => {
                    const div = document.createElement('div');
                    div.className = 'file-item';
                    const cb = document.createElement('input');
                    cb.type = 'checkbox';
                    cb.checked = true;
                    cb.setAttribute('filepath', file.path);
                    cb.onchange = function() {};
                    div.appendChild(cb);
                    div.appendChild(document.createTextNode(` ${file.name} (${(file.size/1048576).toFixed(2)} MB)`));
                    container.appendChild(div);
                    selectedFiles.push(file.path);
                });
                document.getElementById('searchBtn').disabled = false;
            });
    }
</script>
</body>
</html>
"""

@app.get("/", response_class=HTMLResponse)
async def read_root():
    return HTML_CONTENT

@app.get("/api/files")
async def get_files(path: str = Query(...)):
    if not os.path.isdir(path):
        return JSONResponse({"error": "Path does not exist"}, status_code=400)
    
    files = []
    for root, _, filenames in os.walk(path):
        for filename in filenames:
            file_path = os.path.join(root, filename)
            # 尝试只读取普通文本文件，这里简单跳过常见的非日志大文件如压缩包等
            if not filename.endswith(('.zip', '.gz', '.tar', '.exe', '.dll')):
                files.append({
                    "name": filename,
                    "path": file_path,
                    "size": os.path.getsize(file_path)
                })
    return {"files": files}

@app.get("/api/search")
async def search_logs(request: Request, files: str = Query(...), includes: str = Query(""), excludes: str = Query(""), useRegex: str = Query("false")):
    
    file_list = files.split(',')
    inc_list = [k.strip() for k in includes.split(',') if k.strip()]
    exc_list = [k.strip() for k in excludes.split(',') if k.strip()]
    is_regex = useRegex.lower() == "true"

    # 预编译正则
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

        yield f"data: __STATUS__正在准备读取文件...{chr(10)}{chr(10)}"
        
        for file_path in file_list:
            if total_count > 0:
                yield f"data: __STATUS__当前共匹配 {match_count} 条。正在读取: {os.path.basename(file_path)} ...{chr(10)}{chr(10)}"
            
            try:
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    for line in f:
                        total_count += 1
                        
                        # 如果传递了 request 对象，检查客户端是否断开连接
                        if await request.is_disconnected():
                            return

                        # 匹配逻辑
                        inc_match = all(p.search(line) if is_regex else (p in line) for p in inc_patterns) if inc_patterns else True
                        exc_match = any(p.search(line) if is_regex else (p in line) for p in exc_patterns) if exc_patterns else False

                        if inc_match and not exc_match:
                            match_count += 1
                            if displayed_count < display_limit:
                                displayed_count += 1
                                # 去除换行符作为单条数据发送
                                safe_line = line.strip()
                                yield f"data: [{os.path.basename(file_path)}] {safe_line}{chr(10)}{chr(10)}"
            except Exception as e:
                yield f"data: __STATUS__读取 {file_path} 失败: {str(e)}{chr(10)}{chr(10)}"

        yield f"data: __DONE__{chr(10)}{chr(10)}"

    return StreamingResponse(event_generator(), media_type="text/event-stream")

if __name__ == "__main__":
    print("日志工具已启动，请在浏览器访问: http://127.0.0.1:8000")
    uvicorn.run(app, host="0.0.0.0", port=8000)

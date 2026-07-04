# log_tool.py
import os
import re
import asyncio
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog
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
    <title>大文件日志极速筛选工具</title>
    <style>
        body { font-family: 'Segoe UI', Arial, sans-serif; margin: 20px; background-color: #f0f2f5; color: #333; }
        .container { display: flex; flex-direction: column; gap: 15px; max-width: 1000px; margin: auto; }
        .panel { background: #fff; padding: 20px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }
        h2 { margin-top: 0; border-bottom: 1px solid #eee; padding-bottom: 10px; color: #444; }
        label { font-weight: 600; color: #555; }
        input[type="text"], textarea, select { width: 100%; padding: 8px; margin-top: 5px; border: 1px solid #ccc; border-radius: 4px; box-sizing: border-box; }
        .btn { padding: 10px 18px; color: white; border: none; border-radius: 4px; cursor: pointer; font-weight: bold; transition: 0.2s; font-size: 14px; }
        .btn-green { background: #28a745; } .btn-green:hover { background: #218838; }
        .btn-blue { background: #007bff; } .btn-blue:hover { background: #0069d9; }
        .btn-red { background: #dc3545; } .btn-red:hover { background: #c82333; }
        .btn:disabled { background: #ccc; cursor: not-allowed; }
        .btn-group { display: flex; gap: 15px; margin-bottom: 15px; }
        #fileListContainer { max-height: 250px; overflow-y: auto; border: 1px solid #eee; margin-top: 15px; padding: 10px; background: #fafafa; display: none; border-radius: 4px; }
        .file-item { padding: 3px 0; display: flex; align-items: center; gap: 8px; }
        #statusMsg { margin-top: 12px; font-weight: bold; font-size: 14px; }
        #results { max-height: 60vh; overflow-y: scroll; border: 1px solid #ddd; padding: 10px; background: #1e1e1e; color: #d4d4d4; font-family: 'Consolas', monospace; font-size: 12px; border-radius: 4px; }
        .log-line { white-space: pre-wrap; word-break: break-all; border-bottom: 1px dashed #333; padding: 2px 0; }
        .search-status { font-weight: bold; color: #007bff; margin-bottom: 10px; display: flex; justify-content: space-between; }
        .spinner { border: 3px solid #f3f3f3; border-top: 3px solid #3498db; border-radius: 50%; width: 15px; height: 15px; animation: spin 1s linear infinite; display: inline-block; margin-right: 5px; vertical-align: middle; }
        @keyframes spin { 0% { transform: rotate(0deg); } 100% { transform: rotate(360deg); } }
    </style>
</head>
<body>
    <div class="container">
        <!-- 文件选择区 -->
        <div class="panel">
            <h2>1. 选择日志来源 (系统原生弹窗)</h2>
            <div class="btn-group">
                <button class="btn btn-blue" onclick="pickFolder()">选择 文件夹</button>
                <button class="btn btn-blue" onclick="pickFiles()">选择 多个文件</button>
            </div>
            <div id="statusMsg"></div>
            <div id="fileListContainer"></div>
        </div>

        <!-- 筛选条件区 -->
        <div class="panel">
            <h2>2. 设置筛选条件</h2>
            <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 15px; margin-bottom:15px;">
                <div>
                    <label>包含关键字 (正选，多个用逗号分隔，代表同时包含)</label>
                    <input type="text" id="includeKeywords" placeholder="例如: ERROR,Timeout">
                </div>
                <div>
                    <label>排除关键字 (反选，匹配任意一个则排除)</label>
                    <input type="text" id="excludeKeywords" placeholder="例如: DEBUG,Ping">
                </div>
            </div>
            <div style="display: grid; grid-template-columns: 1fr 1fr 200px 100px 100px; gap: 15px; align-items: flex-end;">
                <div>
                    <label>匹配模式</label>
                    <select id="useRegex">
                        <option value="false">普通文本包含匹配</option>
                        <option value="true">正则表达式匹配</option>
                    </select>
                </div>
                <div>
                    <label>大小写敏感</label>
                    <select id="ignoreCase">
                        <option value="true">忽略大小写</option>
                        <option value="false">区分大小写</option>
                    </select>
                </div>
                <div><button class="btn btn-green" style="width:100%;" id="searchBtn" onclick="startSearch()" disabled>开始筛选</button></div>
                <div><button class="btn" style="background:#6c757d; width:100%;" onclick="clearFiles()">清空列表</button></div>
                <div><button class="btn btn-red" style="width:100%;" id="stopBtn" onclick="stopSearch()">停止</button></div>
            </div>
        </div>

        <!-- 结果显示区 -->
        <div class="panel">
            <h2>3. 筛选结果</h2>
            <div class="search-status">
                <span id="statusText">等待操作...</span>
                <button class="btn" style="background:#6c757d; padding:4px 10px; font-size:12px;" onclick="document.getElementById('results').innerHTML='';">清空显示</button>
            </div>
            <div id="results"></div>
        </div>
    </div>

    <script>
        let eventSource = null;
        let isStopping = false;

        function setStatus(text, color) {
            const status = document.getElementById('statusMsg');
            status.innerHTML = text;
            status.style.color = color;
        }

        function renderFileList(data) {
            const container = document.getElementById('fileListContainer');
            container.innerHTML = '';
            let totalSize = 0;
            
            if (data.files.length === 0) {
                container.style.display = 'none';
                setStatus('未选择任何文件或文件夹内无有效文件！', 'red');
                document.getElementById('searchBtn').disabled = true;
                return;
            }

            container.style.display = 'block';
            data.files.forEach(file => {
                totalSize += file.size;
                const div = document.createElement('div');
                div.className = 'file-item';
                const cb = document.createElement('input');
                cb.type = 'checkbox'; cb.checked = true;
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
            setStatus(statusText, 'green');
            document.getElementById('searchBtn').disabled = false;
        }

        async function pickFolder() {
            setStatus('<span class="spinner"></span> 正在弹出系统文件夹选择框...', 'blue');
            try {
                const res = await fetch('/api/pick_folder');
                const data = await res.json();
                if (data.error) setStatus('发生错误：' + data.error, 'red');
                else renderFileList(data);
            } catch (e) {
                setStatus('请求失败：' + e, 'red');
            }
        }

        async function pickFiles() {
            setStatus('<span class="spinner"></span> 正在弹出系统文件选择框... (支持Ctrl/Shift多选)', 'blue');
            try {
                const res = await fetch('/api/pick_files');
                const data = await res.json();
                if (data.error) setStatus('发生错误：' + data.error, 'red');
                else renderFileList(data);
            } catch (e) {
                setStatus('请求失败：' + e, 'red');
            }
        }

        function clearFiles() {
            document.getElementById('fileListContainer').innerHTML = '';
            document.getElementById('fileListContainer').style.display = 'none';
            document.getElementById('statusMsg').innerText = '';
            document.getElementById('searchBtn').disabled = true;
        }

        function startSearch() {
            const includes = document.getElementById('includeKeywords').value;
            const excludes = document.getElementById('excludeKeywords').value;
            const useRegex = document.getElementById('useRegex').value;
            const ignoreCase = document.getElementById('ignoreCase').value;
            
            const checkboxes = document.querySelectorAll('#fileListContainer input[type="checkbox"]');
            let selectedFiles = [];
            checkboxes.forEach(cb => { if (cb.checked) selectedFiles.push(cb.getAttribute('filepath')); });

            if (selectedFiles.length === 0) { alert("请至少保留一个选中的文件"); return; }

            document.getElementById('results').innerHTML = '';
            const status = document.getElementById('statusText');
            status.innerHTML = '<span class="spinner"></span> 正在后台极速读取和匹配...';
            
            if (eventSource) eventSource.close();
            isStopping = false;
            document.getElementById('stopBtn').disabled = false;

            const params = new URLSearchParams({
                includes: includes, excludes: excludes, useRegex: useRegex, ignoreCase: ignoreCase, files: selectedFiles.join(',')
            });

            eventSource = new EventSource('/api/search?' + params.toString());
            let count = 0;
            const resultsDiv = document.getElementById('results');

            eventSource.onmessage = function(event) {
                if (isStopping) return;

                if (event.data === '__DONE__') {
                    eventSource.close();
                    status.innerHTML = `搜索完成！共找到 <b style="color:green">${count}</b> 条匹配记录。`;
                    document.getElementById('stopBtn').disabled = true;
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
                if (!isStopping) status.innerHTML = "搜索中断或发生网络错误。";
                eventSource.close();
                document.getElementById('stopBtn').disabled = true;
            };
        }

        function stopSearch() {
            if (eventSource) {
                isStopping = true;
                eventSource.close();
                eventSource = null;
                document.getElementById('statusText').innerHTML = "用户手动停止搜索。";
                document.getElementById('stopBtn').disabled = true;
            }
        }
    </script>
</body>
</html>
"""

@app.get("/", response_class=HTMLResponse)
async def read_root():
    return HTML_CONTENT

# === 系统 UI 弹窗逻辑 ===
def get_folder_blocking():
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    folder_path = filedialog.askdirectory(title="选择日志所在文件夹")
    root.destroy()
    return folder_path

def get_files_blocking():
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    file_paths = filedialog.askopenfilenames(title="选择一个或多个日志文件 (支持Ctrl/Shift多选)")
    root.destroy()
    return file_paths

@app.get("/api/pick_folder")
async def pick_folder():
    try:
        folder_path = await asyncio.to_thread(get_folder_blocking)
        if not folder_path: return {"files": [], "invalid_count": 0}
            
        files = []
        for root_dir, _, filenames in os.walk(folder_path):
            for filename in filenames:
                file_path = os.path.join(root_dir, filename)
                if not filename.endswith(('.zip', '.gz', '.tar', '.exe', '.dll')):
                    files.append({
                        "name": os.path.relpath(file_path, folder_path),
                        "path": file_path,
                        "size": os.path.getsize(file_path)
                    })
        return {"files": files, "invalid_count": 0}
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)

@app.get("/api/pick_files")
async def pick_files():
    try:
        file_paths = await asyncio.to_thread(get_files_blocking)
        files = []
        for fp in file_paths:
            files.append({"name": os.path.basename(fp), "path": fp, "size": os.path.getsize(fp)})
        return {"files": files, "invalid_count": 0}
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)

# === 极速筛选引擎 (原生同步读取 + 队列异步输出) ===
@app.get("/api/search")
async def search_logs(request: Request, files: str = Query(...), includes: str = Query(""), excludes: str = Query(""), useRegex: str = Query("false"), ignoreCase: str = Query("true")):
    
    file_list = files.split(',')
    inc_list = [k.strip() for k in includes.split(',') if k.strip()]
    exc_list = [k.strip() for k in excludes.split(',') if k.strip()]
    
    is_regex = useRegex.lower() == "true"
    is_ignore_case = ignoreCase.lower() == "true"

    # 预编译匹配规则
    if is_regex:
        flags = re.IGNORECASE if is_ignore_case else 0
        inc_patterns = [re.compile(k, flags) for k in inc_list]
        exc_patterns = [re.compile(k, flags) for k in exc_list]
    else:
        if is_ignore_case:
            inc_patterns = [k.lower() for k in inc_list]
            exc_patterns = [k.lower() for k in exc_list]
        else:
            inc_patterns = inc_list
            exc_patterns = exc_list

    q = queue.Queue(maxsize=10000)
    stop_event = threading.Event()

    def background_worker():
        try:
            total_count = 0
            match_count = 0
            displayed_count = 0
            display_limit = 10000

            q.put_nowait("data: __STATUS__正在极速扫描...\n\n")
            
            for file_path in file_list:
                if stop_event.is_set(): break
                if total_count > 0:
                    while q.full():
                        if stop_event.is_set(): break
                        time.sleep(0.01)
                    if stop_event.is_set(): break
                    q.put_nowait(f"data: __STATUS__当前匹配 {match_count} 条。开始读取: {os.path.basename(file_path)} ...\n\n")
                
                try:
                    # Python 最快的原生同步读取方法
                    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                        for line in f:
                            if stop_event.is_set(): break
                            total_count += 1
                            
                            if is_ignore_case and not is_regex:
                                check_line = line.lower()
                            else:
                                check_line = line

                            inc_match = all(p.search(check_line) if is_regex else (p in check_line) for p in inc_patterns) if inc_patterns else True
                            exc_match = any(p.search(check_line) if is_regex else (p in check_line) for p in exc_patterns) if exc_patterns else False

                            if inc_match and not exc_match:
                                match_count += 1
                                if displayed_count < display_limit:
                                    displayed_count += 1
                                    
                                    # 简易防背压机制：如果前端收得慢队列满了，稍等一下，既能保护内存也能调节速度
                                    while q.full():
                                        if stop_event.is_set(): break
                                        time.sleep(0.01)
                                    if stop_event.is_set(): break
                                    q.put_nowait(f"data: [{os.path.basename(file_path)}] {line.strip()}\n\n")
                except Exception as e:
                    while q.full():
                        if stop_event.is_set(): break
                        time.sleep(0.01)
                    if stop_event.is_set(): break
                    q.put_nowait(f"data: __STATUS__读取 {file_path} 失败: {str(e)}\n\n")
            
            q.put_nowait("data: __DONE__\n\n")
        except Exception as e:
            try: 
                q.put_nowait(f"data: __STATUS__发生严重错误: {str(e)}\n\n")
                q.put_nowait("data: __DONE__\n\n")
            except: pass

    async def event_generator():
        loop = asyncio.get_running_loop()
        
        t = threading.Thread(target=background_worker, daemon=True)
        t.start()

        try:
            while True:
                if await request.is_disconnected():
                    stop_event.set()
                    break
                
                # 零阻塞式抓取队列数据，比同步阻塞 await 更加稳定
                try:
                    msg = q.get_nowait()
                    if msg == "data: __DONE__\n\n":
                        break
                    yield msg
                except queue.Empty:
                    # 队列为空时让出控制权，给前端检测是否断开的时间
                    await asyncio.sleep(0.01)
        finally:
            stop_event.set()

    return StreamingResponse(event_generator(), media_type="text/event-stream")

if __name__ == "__main__":
    print("日志工具已启动，请在浏览器访问: http://127.0.0.1:8000")
    print("极速版启动完毕。")
    uvicorn.run(app, host="0.0.0.0", port=8000)


const consoleEl = document.getElementById('console');
const form = document.getElementById('cmd-form');
const input = document.getElementById('cmd-input');
const tabs = document.getElementById('tabs-container');
const statusEl = document.getElementById('status');

let sessions = [];
let activeSessionId = null;
let currentPath = '';

function appendText(text) {
    consoleEl.textContent += text;
    consoleEl.scrollTop = consoleEl.scrollHeight;
}

function renderTabs() {
    tabs.replaceChildren();

    sessions.forEach(s => {
        const tab = document.createElement('div');
        tab.className = 'tab' + (s.id === activeSessionId ? ' active' : '');

        const title = document.createElement('span');
        title.textContent = s.name;

        const close = document.createElement('button');
        close.className = 'close-btn';
        close.textContent = '×';

        close.onclick = e => {
            e.stopPropagation();
            closeSession(s.id);
        };

        tab.append(title, close);
        tab.onclick = () => switchSession(s.id);
        tabs.append(tab);
    });
}

async function fetchSessions() {
    try {
        const response = await fetch('/api/sessions');
        const data = await response.json();

        sessions = data.sessions || [];

        if (!sessions.some(s => s.id === activeSessionId)) {
            activeSessionId = null;
        }

        if (!activeSessionId && sessions.length) {
            switchSession(sessions[0].id);
        } else if (!sessions.length) {
            form.hidden = true;
            consoleEl.textContent = 'No active terminal. New Terminal চাপুন।';
        }

        renderTabs();
    } catch (error) {
        statusEl.textContent = 'Server connection error';
    }
}

async function createSession() {
    try {
        const response = await fetch('/api/session/create', {
            method: 'POST'
        });

        const data = await response.json();

        if (!data.ok) throw new Error(data.error);

        await fetchSessions();
        switchSession(data.id);

        statusEl.textContent = data.name + ' created';
    } catch (error) {
        alert(error.message);
    }
}

async function closeSession(id) {
    if (!confirm('এই terminal বন্ধ করবেন?')) return;

    await fetch('/api/session/close', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id })
    });

    if (activeSessionId === id) activeSessionId = null;

    await fetchSessions();
}

function switchSession(id) {
    activeSessionId = id;

    // গুরুত্বপূর্ণ Fix: hidden attribute সরানো হচ্ছে
    form.hidden = false;
    form.style.display = 'flex';

    const session = sessions.find(s => s.id === id);

    consoleEl.textContent =
        '[Connected: ' + (session?.name || 'terminal') + ']\n';

    renderTabs();
    input.focus();
}

form.addEventListener('submit', async e => {
    e.preventDefault();

    const cmd = input.value.trim();

    if (!cmd || !activeSessionId) return;

    appendText('\n$ ' + cmd + '\n');
    input.value = '';

    try {
        const response = await fetch('/api/run', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                session_id: activeSessionId,
                cmd: cmd
            })
        });

        const data = await response.json();

        if (!response.ok || !data.ok) {
            appendText('[Error] ' + (data.error || 'Command failed') + '\n');
        }
    } catch (error) {
        appendText('[Connection Error]\n');
    }
});

async function poll() {
    if (activeSessionId) {
        try {
            const response = await fetch(
                '/api/output?session_id=' +
                encodeURIComponent(activeSessionId)
            );

            const data = await response.json();

            if (data.output) appendText(data.output);

            if (data.error) fetchSessions();
        } catch (error) {}
    }

    setTimeout(poll, 400);
}

document.getElementById('btn-new-tab').onclick = createSession;

document.getElementById('btn-import').onclick = async () => {
    appendText('\n[System] Installing requirements...\n');

    try {
        const response = await fetch('/api/import', {
            method: 'POST'
        });

        const data = await response.json();

        appendText(data.output || '');
        appendText('\n' + (data.ok ? 'Success' : 'Failed') + '\n');
    } catch (error) {
        appendText(String(error));
    }
};

// File Manager
const filePanel = document.getElementById('file-panel');
const fileList = document.getElementById('file-list');
const pathLabel = document.getElementById('path-label');
const uploadInput = document.getElementById('upload-input');

document.getElementById('btn-files').onclick = () => {
    filePanel.hidden = !filePanel.hidden;

    if (!filePanel.hidden) loadFiles(currentPath);
};

async function loadFiles(path = '') {
    currentPath = path;
    pathLabel.textContent = '/' + path;
    fileList.replaceChildren();

    try {
        const response = await fetch(
            '/api/files?path=' + encodeURIComponent(path)
        );

        const data = await response.json();

        if (!data.ok) throw new Error(data.error);

        if (data.parent !== null) {
            const up = document.createElement('button');
            up.textContent = '⬆ ..';
            up.onclick = () => loadFiles(data.parent);
            fileList.append(up);
        }

        data.items.forEach(item => {
            const row = document.createElement('div');
            row.className = 'file-row';

            const open = document.createElement('button');
            open.className = 'file-open';
            open.textContent = (item.is_dir ? '📁 ' : '📄 ') + item.name;

            open.onclick = () => {
                if (item.is_dir) {
                    loadFiles(path ? path + '/' + item.name : item.name);
                }
            };

            row.append(open);

            const rename = document.createElement('button');
            rename.textContent = '✏️ Rename';

            rename.onclick = async () => {
                const name = prompt('নতুন নাম লিখুন:', item.name);

                if (!name || !name.trim() || name.trim() === item.name) return;

                const response = await fetch('/api/files/rename', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        path,
                        old_name: item.name,
                        new_name: name.trim()
                    })
                });

                const result = await response.json();

                if (!result.ok) alert(result.error);
                else loadFiles(path);
            };

            row.append(rename);

            if (!item.is_dir && item.name.toLowerCase().endsWith('.zip')) {
                const unzip = document.createElement('button');
                unzip.textContent = 'Unzip';

                unzip.onclick = async () => {
                    const response = await fetch('/api/files/unzip', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                            file: path ? path + '/' + item.name : item.name,
                            path
                        })
                    });

                    const result = await response.json();

                    alert(result.message || result.error);
                    loadFiles(path);
                };

                row.append(unzip);
            }

            fileList.append(row);
        });
    } catch (error) {
        fileList.textContent = error.message;
    }
}

// New Folder
document.getElementById('btn-mkdir').onclick = async () => {
    const name = prompt('নতুন Folder-এর নাম লিখুন:');

    if (!name || !name.trim()) return;

    const response = await fetch('/api/files/mkdir', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            path: currentPath,
            name: name.trim()
        })
    });

    const data = await response.json();

    if (!data.ok) alert(data.error);
    else loadFiles(currentPath);
};

// Upload
document.getElementById('btn-upload').onclick = () => {
    uploadInput.click();
};

uploadInput.onchange = async () => {
    if (!uploadInput.files.length) return;

    const fd = new FormData();
    fd.append('path', currentPath);

    for (const file of uploadInput.files) {
        fd.append('files', file);
    }

    const response = await fetch('/api/files/upload', {
        method: 'POST',
        body: fd
    });

    const data = await response.json();

    alert(data.ok
        ? 'Uploaded: ' + data.saved.join(', ')
        : data.error
    );

    uploadInput.value = '';
    loadFiles(currentPath);
};

fetchSessions();
poll();

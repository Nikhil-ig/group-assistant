// State
let currentGroupId = null;

// Init
window.onload = function () {
    const urlParams = new URLSearchParams(window.location.search);
    const groupId = urlParams.get('groupId');
    if (groupId) {
        document.getElementById('groupId').value = groupId;
        loadGroup();
    }
};

// Navigation
function switchTab(tabName) {
    document.querySelectorAll('.nav-item').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(c => c.classList.add('hidden'));

    // Find nav item by text content (simple hack) or add IDs to nav items
    const navItems = Array.from(document.querySelectorAll('.nav-item'));
    const targetNav = navItems.find(n => n.textContent.toLowerCase().includes(tabName));
    if (targetNav) targetNav.classList.add('active');

    document.getElementById(`tab-${tabName}`).classList.remove('hidden');

    if (tabName === 'blacklist') {
        loadBlacklist();
    }
}

// API Calls
async function loadGroup() {
    const groupId = document.getElementById('groupId').value.trim();
    if (!groupId) return;
    currentGroupId = groupId;

    try {
        const res = await fetch(`/api/groups/${groupId}`);
        if (!res.ok) throw new Error('Group not found');
        const data = await res.json();

        // Update UI
        document.getElementById('welcomeMsg').value = data.welcome_msg || '';
        document.getElementById('helplineId').value = data.helpline_group_id || '';
        document.getElementById('autoDeleteToggle').checked = data.auto_delete_commands || false;

        // Advanced Moderation
        document.getElementById('nightModeToggle').checked = data.night_mode_enabled || false;
        document.getElementById('nightStart').value = data.night_mode_start || 0;
        document.getElementById('nightEnd').value = data.night_mode_end || 7;

        document.getElementById('blockStickers').checked = data.block_stickers || false;
        document.getElementById('blockGifs').checked = data.block_gifs || false;
        document.getElementById('blockVoice').checked = data.block_voice || false;
        document.getElementById('blockLinks').checked = data.block_links || false;

        document.getElementById('logChannelId').value = data.log_channel_id || '';

        document.getElementById('groupNameDisplay').textContent = data.group_name || 'Unknown Group';

        // Real Stats
        if (data.stats) {
            document.getElementById('memberCount').textContent = data.stats.members || 0;
            document.getElementById('banCount').textContent = data.stats.bans || 0;
            document.getElementById('messagesToday').textContent = data.stats.messages_today || 0;
            document.getElementById('activeStatus').textContent = "Online";
        }

        document.getElementById('dashboardContent').classList.remove('hidden');
        document.getElementById('loginCard').classList.add('hidden');

        // Load Data
        loadMembers();
        loadModeration();
        loadChat();
        loadBlacklist(); // Load blacklist
    } catch (error) {
        alert('Error loading group: ' + error.message);
    }
}

async function saveConfig() {
    const groupId = document.getElementById('groupId').value;
    const welcomeMsg = document.getElementById('welcomeMsg').value;
    const helplineId = document.getElementById('helplineId').value;
    const autoDelete = document.getElementById('autoDeleteToggle').checked;

    // Advanced
    const nightMode = document.getElementById('nightModeToggle').checked;
    const nightStart = parseInt(document.getElementById('nightStart').value);
    const nightEnd = parseInt(document.getElementById('nightEnd').value);

    const blockStickers = document.getElementById('blockStickers').checked;
    const blockGifs = document.getElementById('blockGifs').checked;
    const blockVoice = document.getElementById('blockVoice').checked;
    const blockLinks = document.getElementById('blockLinks').checked;

    const logChannelId = document.getElementById('logChannelId').value ? parseInt(document.getElementById('logChannelId').value) : null;

    try {
        const response = await fetch(`/api/groups/${groupId}/config`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                welcome_msg: welcomeMsg,
                helpline_group_id: helplineId ? parseInt(helplineId) : null,
                auto_delete_commands: autoDelete,
                night_mode_enabled: nightMode,
                night_mode_start: nightStart,
                night_mode_end: nightEnd,
                block_stickers: blockStickers,
                block_gifs: blockGifs,
                block_voice: blockVoice,
                block_links: blockLinks,
                log_channel_id: logChannelId
            })
        });

        if (response.ok) {
            showToast('Settings saved successfully!', 'success');
        } else {
            showToast('Failed to save settings', 'error');
        }
    } catch (error) {
        showToast('Error saving settings: ' + error.message, 'error');
    }
}

async function loadMembers() {
    const res = await fetch(`/api/groups/${currentGroupId}/members`);
    const members = await res.json();
    const list = document.getElementById('membersList');

    list.innerHTML = members.map(m => `
        <div class="list-item">
            <div class="flex-row">
                <div class="avatar">${m.full_name[0]}</div>
                <div>
                    <div style="font-weight: 600;">${m.full_name}</div>
                    <div class="text-muted">@${m.username || 'unknown'}</div>
                </div>
            </div>
            <span class="badge ${m.status === 'admin' ? 'admin' : ''}">${m.status}</span>
        </div>
    `).join('');

    document.getElementById('memberCount').textContent = members.length;
}

async function loadModeration() {
    const [bansRes, rulesRes] = await Promise.all([
        fetch(`/api/groups/${currentGroupId}/bans`),
        fetch(`/api/groups/${currentGroupId}/rules`)
    ]);
    const bans = await bansRes.json();
    const rules = await rulesRes.json();

    document.getElementById('bansList').innerHTML = bans.length ? bans.map(b => `
        <div class="list-item">
            <span>User ID: ${b.user_id}</span>
            <span class="badge banned">${b.reason}</span>
        </div>
    `).join('') : '<div class="text-muted" style="padding:1rem">No active bans</div>';

    document.getElementById('rulesList').innerHTML = rules.length ? rules.map((r, i) => `
        <div class="list-item">
            <span>${i + 1}. ${r.text}</span>
        </div>
    `).join('') : '<div class="text-muted" style="padding:1rem">No rules defined</div>';
}

async function loadChat() {
    const res = await fetch(`/api/groups/${currentGroupId}/chat`);
    const messages = await res.json();
    const box = document.getElementById('chatBox');

    box.innerHTML = messages.map(m => `
        <div class="message ${m.is_admin_reply ? 'admin' : ''}">
            <div class="meta">${m.user_name} • ${new Date(m.created_at).toLocaleTimeString()}</div>
            <div class="bubble">${m.text}</div>
        </div>
    `).join('');
    box.scrollTop = box.scrollHeight;
}

async function sendReply() {
    const input = document.getElementById('chatInput');
    const text = input.value;
    if (!text) return;

    await fetch(`/api/groups/${currentGroupId}/chat/reply`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            user_id: 0,
            user_name: "Admin",
            text: text
        })
    });

    input.value = '';
    loadChat();
}

async function seedData() {
    if (!confirm("Add dummy data?")) return;
    await fetch(`/api/debug/seed/${currentGroupId}`, { method: 'POST' });
    refreshAll();
}

// async function loadBlacklist() {
//     const groupId = document.getElementById('groupId').value;
//     const tbody = document.querySelector('#blacklistTable tbody');
//     tbody.innerHTML = '<tr><td colspan="5">Loading...</td></tr>';

//     try {
//         const response = await fetch(`/api/groups/${groupId}/blacklist`);
//         const items = await response.json();

//         tbody.innerHTML = '';
//         items.forEach(item => {
//             const row = `
//                 <tr>
//                     <td><img src="/api/groups/${groupId}/blacklist/preview/${item.id}" style="width:50px;height:50px;object-fit:cover;border-radius:4px;" onerror="this.style.display='none'"/></td>
//                     <td>${item.type}</td>
//                     <td><code>${item.file_unique_id}</code></td>
//                     <td>${item.added_by}</td>
//                     <td>
//                         <button class="btn-sm btn-danger" onclick="deleteBlacklistItem(${item.id})">Remove</button>
//                     </td>
//                 </tr>`;
//             tbody.innerHTML += row;
//         });

//         if (items.length === 0) {
//             tbody.innerHTML = '<tr><td colspan="5">No blacklisted items found.</td></tr>';
//         }
//     } catch (error) {
//         tbody.innerHTML = '<tr><td colspan="5">Error loading blacklist.</td></tr>';
//     }
// }

async function loadBlacklist() {
    const groupId = document.getElementById('groupId').value;
    const tbody = document.querySelector('#blacklistTable tbody');

    // Show loading state
    tbody.innerHTML = `
        <tr>
            <td colspan="5" style="text-align:center; padding: 1rem;">
                <div class="spinner-border spinner-border-sm" role="status">
                    <span class="visually-hidden">Loading...</span>
                </div>
                Loading blacklist...
            </td>
        </tr>
    `;

    try {
        const response = await fetch(`/api/groups/${groupId}/blacklist`);
        if (!response.ok) {
            throw new Error(`HTTP ${response.status}`);
        }
        const items = await response.json();

        if (!Array.isArray(items) || items.length === 0) {
            tbody.innerHTML = `
                <tr>
                    <td colspan="5" style="text-align:center; padding: 1rem;">
                        No blacklisted items found.
                    </td>
                </tr>
            `;
            return;
        }

        const fragment = document.createDocumentFragment();

        items.forEach(item => {
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td>
                    <img 
                        loading="lazy"
                        src="/api/groups/${groupId}/blacklist/preview/${item.id}"
                        alt="Preview"
                        style="width:50px; height:50px; object-fit:cover; border-radius:4px;"
                        onerror="this.src='/images/placeholder.png'; this.onerror=null;"
                    />
                </td>
                <td>${escapeHtml(item.type)}</td>
                <td><code>${escapeHtml(item.file_unique_id)}</code></td>
                <td>${escapeHtml(String(item.added_by))}</td>
                <td>
                    <button class="btn-sm btn-danger" type="button" onclick="deleteBlacklistItem(${item.id})">
                        Remove
                    </button>
                </td>
            `;
            fragment.appendChild(tr);
        });

        tbody.innerHTML = "";
        tbody.appendChild(fragment);

    } catch (error) {
        console.error("Blacklist Load Error:", error);
        tbody.innerHTML = `
            <tr>
                <td colspan="5" style="text-align:center; color:red; padding: 1rem;">
                    Failed to load blacklist. Please try again.
                </td>
            </tr>
        `;
    }
}

// Helper to prevent XSS (optional but recommended)
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}


async function deleteBlacklistItem(itemId) {
    if (!confirm('Are you sure you want to remove this item from the blacklist?')) return;

    const groupId = document.getElementById('groupId').value;
    try {
        const response = await fetch(`/api/groups/${groupId}/blacklist/${itemId}`, {
            method: 'DELETE'
        });

        if (response.ok) {
            loadBlacklist();
            showToast('Item removed from blacklist', 'success');
        } else {
            showToast('Failed to delete item', 'error');
        }
    } catch (error) {
        showToast('Error deleting item: ' + error.message, 'error');
    }
}

// Utils
function showToast(msg, type) {
    // Simple alert for now, can be upgraded to a real toast
    alert(msg);
}

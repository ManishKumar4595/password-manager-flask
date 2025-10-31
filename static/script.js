let selectedId = null;

async function fetchCreds(q='') {
  const url = '/api/credentials' + (q ? '?q='+encodeURIComponent(q) : '');
  const res = await fetch(url);
  return res.json();
}

function renderList(creds){
  const list = document.getElementById('list');
  list.innerHTML = '';
  creds.forEach(c=>{
    const div = document.createElement('div');
    div.className='item';
    div.innerHTML = `<div class="meta"><strong>${c.site}</strong><br>${c.username||''}</div>
      <div>
        <button data-id="${c.id}" class="viewBtn">View</button>
        <button data-id="${c.id}" class="selectBtn">Select</button>
      </div>`;
    list.appendChild(div);
  });
  document.querySelectorAll('.viewBtn').forEach(b=>{
    b.onclick = async ()=> {
      const id = b.dataset.id;
      const res = await fetch('/api/credentials/'+id);
      const data = await res.json();
      alert('Password for '+data.site+': '+data.password);
    };
  });
  document.querySelectorAll('.selectBtn').forEach(b=>{
    b.onclick = async ()=> {
      const id = b.dataset.id;
      const res = await fetch('/api/credentials/'+id);
      const data = await res.json();
      document.getElementById('site').value = data.site;
      document.getElementById('username').value = data.username;
      document.getElementById('password').value = data.password;
      selectedId = id;
      document.getElementById('updateBtn').disabled = false;
      document.getElementById('deleteBtn').disabled = false;
      document.getElementById('copyBtn').disabled = false;
    };
  });
}

document.getElementById('saveBtn').addEventListener('click', async ()=>{
  const site = document.getElementById('site').value;
  const username = document.getElementById('username').value;
  const password = document.getElementById('password').value;
  const res = await fetch('/api/credentials', {
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body: JSON.stringify({site, username, password})
  });
  if (res.ok){
    document.getElementById('site').value='';
    document.getElementById('username').value='';
    document.getElementById('password').value='';
    loadAll();
  } else {
    alert('Error saving');
  }
});

document.getElementById('updateBtn').addEventListener('click', async ()=>{
  if(!selectedId) return;
  const site = document.getElementById('site').value;
  const username = document.getElementById('username').value;
  const password = document.getElementById('password').value;
  const res = await fetch('/api/credentials/'+selectedId, {
    method:'PUT',
    headers:{'Content-Type':'application/json'},
    body: JSON.stringify({site, username, password})
  });
  if(res.ok){ loadAll(); resetSelection(); }
});

document.getElementById('deleteBtn').addEventListener('click', async ()=>{
  if(!selectedId) return;
  if(!confirm('Delete selected credential?')) return;
  const res = await fetch('/api/credentials/'+selectedId, { method:'DELETE' });
  if(res.ok){ loadAll(); resetSelection(); }
});

document.getElementById('copyBtn').addEventListener('click', async ()=>{
  if(!selectedId) return;
  const res = await fetch('/api/credentials/'+selectedId);
  const data = await res.json();
  await navigator.clipboard.writeText(data.password);
  alert('Password copied to clipboard');
});

document.getElementById('showAll').addEventListener('click', loadAll);
document.getElementById('search').addEventListener('input', async (e)=>{
  const q = e.target.value;
  const creds = await fetchCreds(q);
  renderList(creds);
});

function resetSelection(){
  selectedId = null;
  document.getElementById('updateBtn').disabled = true;
  document.getElementById('deleteBtn').disabled = true;
  document.getElementById('copyBtn').disabled = true;
  document.getElementById('site').value='';
  document.getElementById('username').value='';
  document.getElementById('password').value='';
}

async function loadAll(){ renderList(await fetchCreds()); }

window.onload = loadAll;

'use strict';

// Separate summaries from large word lists. Opening Riwayat reads only summaries.
// Both stores share a [server URL, job ID] key. Never store credentials or audio here.
const resultCache = (() => {
  const limit = 15;
  let database;

  function open() {
    if (!database) database = new Promise((resolve, reject) => {
      const request = indexedDB.open('notula-results', 1);
      request.onupgradeneeded = () => {
        request.result.createObjectStore('history');
        request.result.createObjectStore('results');
      };
      request.onerror = request.onblocked = () => reject(new Error('Penyimpanan lokal tidak tersedia.'));
      request.onsuccess = () => {
        const db = request.result;
        db.onversionchange = () => { db.close(); database = null; };
        resolve(db);
      };
    });
    return database;
  }

  async function read(store, key) {
    const db = await open();
    return new Promise((resolve, reject) => {
      const table = db.transaction(store).objectStore(store);
      const request = key ? table.get(key) : table.getAll();
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
  }

  // Insertion, pruning and deletion must commit atomically, even with multiple tabs open.
  async function write(base, id, item, payload) {
    const db = await open();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(['history', 'results'], 'readwrite');
      tx.oncomplete = () => resolve();
      tx.onabort = () => reject(new Error('Gagal memperbarui salinan lokal.'));
      const history = tx.objectStore('history');
      const results = tx.objectStore('results');
      function remove(key) {
        history.delete(key);
        results.delete(key);
      }
      if (!item) return remove([base, id]);

      const created = item.created_at || new Date().toISOString();
      history.put({
        base, job_id: id, filename: item.filename || payload.metadata.filename,
        status: 'completed', created_at: created, updated_at: item.updated_at || created
      }, [base, id]);
      results.put(payload, [base, id]);
      const all = history.getAll();
      all.onsuccess = () => {
        for (const row of all.result.sort(newest).slice(limit)) remove([row.base, row.job_id]);
      };
    });
  }

  function newest(a, b) {
    return Date.parse(b.updated_at || b.created_at) - Date.parse(a.updated_at || a.created_at);
  }

  return {
    limit, newest,
    list: async base => (await read('history')).filter(row => row.base === base),
    get: (base, id) => read('results', [base, id]),
    save: (base, item, payload) => write(base, item.job_id, item, payload),
    remove: (base, id) => write(base, id)
  };
})();

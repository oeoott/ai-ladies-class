// 개발용 리셋: 새로고침하면 브라우저에 남은 마음숲 기록을 모두 지우고 첫 방문("시작하기")부터 시작한다.
// main.jsx가 개발 모드(import.meta.env.DEV)에서만 이 파일을 불러온다. 배포 빌드에는 들어가지 않는다.
// 켜는 방법 (둘 중 하나):
// - frontend/.env.local에 VITE_RESET_ON_LOAD=true → 새로고침할 때마다 리셋
// - 주소 뒤에 ?reset=1 → 한 번만 리셋하고 주소에서 reset을 지움
// 빼려면 이 파일을 지우고 main.jsx의 devReset 분기를 없앤다.

const ASYNC_LIMIT_MS = 2000 // 지우기가 막혀도 앱이 뜨지 않는 일은 없게

export function resetReason(env, search) {
  if (new URLSearchParams(search).get('reset') === '1') return 'query'
  if (env?.VITE_RESET_ON_LOAD === 'true') return 'env'
  return null
}

function settle(promise) {
  return Promise.race([
    Promise.resolve(promise).catch(() => {}),
    new Promise((resolve) => setTimeout(resolve, ASYNC_LIMIT_MS)),
  ])
}

function clearCookies(doc) {
  for (const part of doc.cookie ? doc.cookie.split(';') : []) {
    const name = part.split('=')[0].trim()
    if (name) doc.cookie = `${name}=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/`
  }
}

function deleteDatabase(idb, name) {
  return new Promise((resolve) => {
    const request = idb.deleteDatabase(name)
    request.onsuccess = request.onerror = request.onblocked = () => resolve()
  })
}

async function clearAsyncStores(win) {
  const jobs = []
  if (win.indexedDB?.databases) {
    jobs.push(win.indexedDB.databases().then((list) =>
      Promise.all(list.filter((db) => db.name).map((db) => deleteDatabase(win.indexedDB, db.name)))))
  }
  if (win.caches?.keys) {
    jobs.push(win.caches.keys().then((names) => Promise.all(names.map((name) => win.caches.delete(name)))))
  }
  if (win.navigator?.serviceWorker?.getRegistrations) {
    jobs.push(win.navigator.serviceWorker.getRegistrations().then((regs) => Promise.all(regs.map((r) => r.unregister()))))
  }
  await settle(Promise.all(jobs))
}

// 앱을 그리기 전에 부른다. 지웠으면 이유('env' 또는 'query'), 아니면 null.
export async function devReset({ env = import.meta.env, win = globalThis.window } = {}) {
  const reason = resetReason(env, win.location.search)
  if (!reason) return null

  for (const storage of ['localStorage', 'sessionStorage']) {
    try {
      win[storage].clear()
    } catch {
      // 저장소를 쓸 수 없는 브라우저: 지울 것도 없다
    }
  }
  try {
    clearCookies(win.document)
  } catch {
    // 쿠키를 읽을 수 없음
  }
  await clearAsyncStores(win)

  if (reason === 'query') {
    const url = new URL(win.location.href)
    url.searchParams.delete('reset')
    win.history.replaceState(win.history.state, '', url.pathname + url.search + url.hash)
  }
  console.info(`[devReset] 브라우저 저장소를 비웠어요 (${reason === 'env' ? 'VITE_RESET_ON_LOAD' : '?reset=1'})`)
  return reason
}

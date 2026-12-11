// 本地开发壳用的假接口：模拟宿主注入的 props.api（路径前缀已省略，直接按 path 分发）。
// 仅用于 `npm run dev` 预览，不参与联邦构建产物。

const MOCK_CONFIG = {
  ncm_api_url: 'http://192.168.1.100:1630',
  playlists: 'https://music.163.com/playlist?id=123456789:我的收藏\nqq:8888888888:QQ 精选',
  media_server: ['Plex'],
  cron: '0 4 * * *',
  exact_match: true,
  subscribe_user: '歌单订阅',
  subscribe_workers: 2,
  wy_daily_list: false,
  wy_daily_song: false,
  spotify_client_id: '',
  spotify_client_secret: '',
  qq_recommend_enabled: true,
  qq_recommend_count: 3,
  qq_recommend_track_limit: 100,
}

const MOCK_METRICS = {
  fetch_seconds: 1.8,
  push_seconds: 6.4,
  missing_seconds: 0.2,
  library_requests: 1,
  index_entries: 4821,
  used_index: true,
  reused_snapshot: 0,
}

const MOCK_PLAYLISTS = [
  { server: 'Plex', source: '网易云', name: '我的收藏', total: 30, added: 28, missing: 2, status: 'ok', message: '' },
  { server: 'Plex', source: 'QQ音乐', name: 'QQ 精选', total: 12, added: 0, missing: 0, status: 'error', message: '歌单读取失败', hint: '点「测试读取」确认歌单是否公开、ID 是否正确' },
]

const PENDING = [
  { seq: 1, key: '我记得 赵雷', title: '我记得', artist: '赵雷', album: '署前街少年', duration: 329, duration_text: '05:29', source: '网易云', server: 'Plex', playlist: '我的收藏', hits: 2, first_time: '2026-09-20 04:00:12', last_time: '2026-09-20 04:00:12', subscribe_message: '', album_subscribable: true, granularity: 'album', subscribe_note: '可按专辑或单曲订阅', links: { song: 'https://music.163.com/#/song?id=n1', album: 'https://music.163.com/#/album?id=a1', artist: 'https://music.163.com/#/search/m/?s=赵雷' } },
  { seq: 2, key: '红豆 王菲', title: '红豆', artist: '王菲', album: '畅游', duration: 256, duration_text: '04:16', source: '网易云', server: 'Plex', playlist: '午后咖啡', hits: 1, first_time: '2026-09-20 04:00:12', last_time: '2026-09-20 04:00:12', subscribe_message: '', album_subscribable: true, granularity: 'album', subscribe_note: '可按专辑或单曲订阅', links: { song: 'https://music.163.com/#/song?id=n2', album: '', artist: '' } },
  { seq: 3, key: '晴天 周杰伦', title: '晴天', artist: '周杰伦', album: '叶惠美', duration: 269, duration_text: '04:29', source: 'QQ音乐', server: 'Plex', playlist: 'QQ 精选', hits: 3, first_time: '2026-09-20 04:00:12', last_time: '2026-09-20 04:00:12', subscribe_message: '没有找到可订阅的音乐信息', retry_at: '2026-09-24 05:00:12', retry_in: 2400, album_subscribable: true, granularity: 'album', subscribe_note: '可按专辑或单曲订阅', links: { song: 'https://y.qq.com/n/ryqq/songDetail/q1', album: '', artist: '' } },
  { seq: 4, key: '未知 未知', title: '无专辑示例', artist: '', album: '', duration: 200, duration_text: '03:20', source: 'Spotify', server: 'Plex', playlist: '每日推荐', hits: 1, first_time: '2026-09-20 04:00:12', last_time: '2026-09-20 04:00:12', subscribe_message: '', album_subscribable: false, granularity: 'song', subscribe_note: '只能按单曲订阅（缺专辑信息）', links: { song: '', album: '', artist: '' } },
]

const HISTORY = [
  { seq: 2, key: '起风了 买辣椒也用券', title: '起风了', artist: '买辣椒也用券', album: '起风了', duration_text: '05:26', target: 'song', music_type: 'recording', subscribe_id: 42, keyword: '买辣椒也用券 起风了', source: 'musicbrainz', media_id: 'mb-001', origin: '网易云', playlist: '我的收藏', user: '歌单订阅', time: '2026-09-22 21:04:11', links: { song: 'https://musicbrainz.org/recording/mb-001', album: 'https://musicbrainz.org/release/mb-album-1', artist: 'https://musicbrainz.org/artist/mb-artist-1' } },
  { seq: 1, key: '署前街少年 赵雷', title: '署前街少年', artist: '赵雷', album: '署前街少年', duration_text: '05:29', target: 'album', music_type: 'album', subscribe_id: 41, keyword: '署前街少年', source: 'musicbrainz', media_id: 'mb-album-2', origin: '网易云', playlist: '我的收藏', user: '歌单订阅', time: '2026-09-22 21:03:50', links: { song: '', album: 'https://musicbrainz.org/release/mb-album-2', artist: 'https://musicbrainz.org/artist/mb-artist-2' } },
]

function summary() {
  return {
    total: PENDING.length,
    failed: PENDING.filter(i => !!(i.subscribe_message || '')).length,
  }
}

function historySummary() {
  return {
    total: HISTORY.length,
    song: HISTORY.filter(i => i.target === 'song').length,
    album: HISTORY.filter(i => i.target === 'album').length,
  }
}

export function createMockApi() {
  const delay = ms => new Promise(resolve => setTimeout(resolve, ms))
  return {
    async get(path) {
      await delay(120)
      if (path.startsWith('/status')) {
        return {
          code: 0, version: '2.7.0', plugin_name: '歌单同步与订阅', running: false, enabled: true,
          username: '开发预览', logged_in: true, ncm_api_url: MOCK_CONFIG.ncm_api_url,
          media_servers: [{ title: 'Plex', value: 'Plex' }, { title: 'Emby', value: 'Emby' }],
          selected_servers: MOCK_CONFIG.media_server, config: { ...MOCK_CONFIG },
          stats: { start_time: '2026-09-20 04:00:12', duration: 42.6, missing: 2, servers: ['Plex'], metrics: MOCK_METRICS, playlists: MOCK_PLAYLISTS },
          pending: summary(), history: historySummary(),
        }
      }
      if (path.startsWith('/check')) {
        return {
          code: 0, ready: true,
          checks: [
            { key: 'ncm', title: 'ncm-api 服务', state: 'warn', message: '连通（版本 3.9.2），但仍是示例地址', hint: '请改成自己机器的 IP 或 compose 服务名' },
            { key: 'server', title: '媒体服务器', state: 'ok', message: '已选择 1 台：Plex' },
            { key: 'playlists', title: '歌单列表', state: 'ok', message: '2 条：网易云 1 个、QQ音乐 1 个' },
            { key: 'qq_recommend', title: 'QQ 推荐歌单', state: 'ok', message: '每轮取 3 个推荐歌单、每个最多 100 首，合并进「QQ推荐」全量替换', hint: '匿名直连官方接口、无需登录；QQ 限速 1 次 / 5 秒，一轮约多花 15 秒' },
            { key: 'host', title: '宿主音乐订阅', state: 'ok', message: '宿主提供音乐搜索 / 识别接口', hint: '搜哪些库由「设置 → 音乐元数据源」决定' },
          ],
          playlists: [{ line: 1, platform: 'netease', name: '我的收藏' }, { line: 2, platform: 'qq', name: 'QQ 精选' }],
          errors: [],
        }
      }
      if (path.startsWith('/probe')) return { code: 0, message: 'ncm-api 连接正常（版本 3.9.2）', version: '3.9.2' }
      if (path.startsWith('/recommendations')) {
        const isNetease = path.includes('netease')
        return {
          code: 0,
          platform: isNetease ? 'netease' : 'qq',
          hint: isNetease ? '当前显示「每日推荐歌单」，需要扫码登录' : '',
          items: isNetease
            ? [
                { platform: 'netease', identifier: '2388086885', name: '每日推荐 · 华语精选', cover: '', track_count: 30, source_url: 'https://music.163.com/#/playlist?id=2388086885' },
                { platform: 'netease', identifier: '864082945', name: '每日推荐 · 深夜电台', cover: '', track_count: 22, source_url: 'https://music.163.com/#/playlist?id=864082945' },
              ]
            : [
                { platform: 'qq', identifier: '8888888888', name: 'QQ推荐 · 热门华语', cover: '', track_count: 50, source_url: 'https://y.qq.com/n/ryqq/playlist/8888888888' },
                { platform: 'qq', identifier: '7777777777', name: 'QQ推荐 · 轻音乐', cover: '', track_count: 40, source_url: 'https://y.qq.com/n/ryqq/playlist/7777777777' },
              ],
          message: '取到 2 个推荐歌单',
        }
      }
      if (path.startsWith('/qrcode/status')) return { code: 0, status: 801, message: '等待扫码', logged_in: false, username: '' }
      if (path.startsWith('/history')) return { code: 0, items: HISTORY, summary: historySummary() }
      if (path.startsWith('/pending')) {
        return {
          code: 0, items: PENDING, summary: summary(), host_music_ready: true,
          stats: { start_time: '2026-09-20 04:00:12', duration: 42.6, missing: 2, metrics: MOCK_METRICS, playlists: MOCK_PLAYLISTS },
          running: false, history: historySummary(),
          targets: [{ value: 'song', label: '歌曲' }, { value: 'album', label: '专辑' }],
        }
      }
      return { code: 1, message: 'mock: 未知路径 ' + path }
    },
    async post(path, body) {
      await delay(160)
      if (path.startsWith('/qrcode') && !path.includes('/status')) {
        const svg = '<svg xmlns="http://www.w3.org/2000/svg" width="180" height="180"><rect width="180" height="180" fill="#fff"/><text x="90" y="95" font-size="14" text-anchor="middle">二维码占位</text></svg>'
        return { code: 0, message: '请使用网易云音乐 App 扫码', key: 'mock-key', qrimg: 'data:image/svg+xml;base64,' + btoa(svg) }
      }
      if (path.startsWith('/logout')) return { code: 0, message: '已退出网易云登录' }
      if (path.startsWith('/recommendations/add')) {
        const items = (body && body.items) || []
        const lines = MOCK_CONFIG.playlists ? MOCK_CONFIG.playlists.split('\n') : []
        items.forEach(i => {
          const line = `${i.platform}:${i.identifier}:${i.name}`
          if (!lines.includes(line)) lines.push(line)
        })
        MOCK_CONFIG.playlists = lines.join('\n')
        return {
          code: 0, message: `已加入 ${items.length} 个歌单`, added: items, skipped: [],
          playlists: MOCK_CONFIG.playlists, run: !!body?.run,
          run_message: body?.run ? '已触发同步，将在 3 秒后开始' : '',
        }
      }
      if (path.startsWith('/run')) return { code: 0, message: '已触发同步，将在 3 秒后开始' }
      if (path.startsWith('/playlists/test')) {
        return { code: 0, message: '读取成功：我的收藏（30 首）', name: '我的收藏', count: 30, sample: ['我记得', '红豆', '晴天'] }
      }
      if (path.startsWith('/pending/subscribe')) {
        const items = (body && body.items) || []
        return {
          code: 0, message: `订阅完成：成功 ${items.length}，失败 0`,
          results: items.map(i => ({ seq: i.seq, title: '演示', target: i.target, ok: true, message: '订阅成功', check: '可按单曲订阅' })),
          summary: summary(), history: historySummary(), search_queued: items.length,
        }
      }
      if (path.startsWith('/pending/remove')) return { code: 0, message: '已移除 0 条', removed: 0, summary: summary() }
      if (path.startsWith('/pending/clear')) return { code: 0, message: '已清理全部 0 条', removed: 0, summary: summary() }
      if (path.startsWith('/history/clear')) return { code: 0, message: '已清空订阅历史 0 条', removed: 0, summary: historySummary() }
      return { code: 0, message: 'mock: 已处理 ' + path }
    },
  }
}

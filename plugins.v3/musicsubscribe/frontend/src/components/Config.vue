<template>
  <section class="ms-config">
    <header class="ms-head">
      <div class="ms-head__brand">
        <div class="ms-head__logo"><v-icon icon="mdi-music-note" size="20" /></div>
        <div class="ms-head__identity">
          <div class="ms-head__crumbs">
            <span>MoviePilot</span>
            <v-icon icon="mdi-chevron-right" size="13" />
            <span>插件</span>
          </div>
          <h1 class="ms-head__title">歌单同步与订阅</h1>
        </div>
      </div>
      <div class="ms-head__actions">
        <span class="ms-chip ms-chip--muted">同步歌单 · 订阅缺歌</span>
        <span v-if="dirty" class="ms-chip ms-chip--warn">有改动未保存</span>
        <v-btn class="ms-head__save" color="primary" variant="flat" prepend-icon="mdi-content-save-outline"
          :loading="saving" @click="save">保存</v-btn>
        <v-btn icon="mdi-close" size="small" variant="text" :aria-label="'关闭'" @click="emit('close')" />
      </div>
    </header>

    <v-tabs v-model="tab" color="primary" density="compact">
      <v-tab value="basic">基本设置</v-tab>
      <v-tab value="playlists">歌单列表</v-tab>
      <v-tab value="advanced">高级设置</v-tab>
    </v-tabs>

    <v-alert v-if="error" class="ma-3 mb-0" density="compact" type="warning" variant="tonal">{{ error }}</v-alert>

    <div class="ms-body">
      <v-skeleton-loader v-if="loading" type="article, article" />
      <template v-else>
        <!-- 基本设置：首次使用只需 3 步 -->
        <template v-if="tab === 'basic'">
          <section class="ms-section">
            <h3 class="ms-section__title">首次使用只需 3 步</h3>
            <p class="ms-hint">
              ① 填 ncm-api 地址 → ② 选媒体服务器 → ③ 到「歌单列表」粘贴歌单链接。
              插件做两件事：把歌单同步成 Plex / Emby 播放列表，把曲库里缺的歌汇总成订阅清单，
              由你决定按歌曲、专辑或整单订阅。
            </p>
            <div class="ms-row">
              <v-text-field v-model="form.ncm_api_url" class="ms-row__grow" label="ncm-api 服务地址"
                placeholder="http://192.168.1.100:1630" />
              <v-btn class="ms-row__btn" variant="tonal" :loading="probing" @click="probe">探测连通性</v-btn>
            </div>
            <p class="ms-hint">网易云的取数与登录都通过本地 ncm-api 容器；容器内 3000 端口建议映射到宿主 1630。</p>
            <v-alert v-if="probeResult" :type="probeResult.code === 0 ? 'success' : 'error'" density="compact"
              variant="tonal" class="mt-2">{{ probeResult.message }}</v-alert>
            <v-select v-model="form.media_server" :items="mediaServers" multiple chips closable-chips
              label="同步到哪些媒体服务器" placeholder="请选择已启用的媒体服务器" />
            <p class="ms-hint">列表来自「设置 → 媒体服务器」里已启用的服务器，支持多选。</p>
          </section>

          <v-divider />

          <section class="ms-section">
            <h3 class="ms-section__title">一键自检</h3>
            <p class="ms-hint">逐项检查服务连通、媒体服务器、歌单格式与宿主音乐订阅能力；配错了会直接告诉你要改哪里。</p>
            <v-btn variant="tonal" prepend-icon="mdi-stethoscope" :loading="checking" @click="runCheck">开始自检</v-btn>
            <div v-if="checkResult" class="ms-check">
              <div v-for="c in checkResult.checks" :key="c.key" :class="['ms-check__row', 'ms-check--' + c.state]">
                <span class="ms-check__state" />
                <span class="ms-check__title">{{ c.title }}</span>
                <span class="ms-check__text">{{ c.message }}<span v-if="c.hint" class="ms-check__hint"> · {{ c.hint }}</span></span>
              </div>
            </div>
          </section>
        </template>

        <!-- 歌单列表：推荐歌单勾选 + 一个框 + 自动识别 -->
        <template v-else-if="tab === 'playlists'">
          <section class="ms-section">
            <h3 class="ms-section__title">推荐歌单勾选</h3>
            <p class="ms-hint">
              勾选 QQ 音乐 / 网易云的推荐歌单，一键加入下方歌单列表并立即同步；之后按定时周期自动同步。
              QQ 匿名可取；网易云优先取匿名「推荐歌单」，失败时回退到需扫码登录的「每日推荐歌单」。只支持公开歌单。
            </p>
            <div class="ms-row">
              <v-select v-model="pickPlatform" :items="pickPlatforms" label="平台" class="ms-row__grow" density="compact" />
              <v-text-field v-model.number="pickLimit" type="number" min="1" max="30" step="1"
                label="拉取数量" class="ms-row__grow" density="compact" />
              <v-btn variant="tonal" prepend-icon="mdi-refresh" :loading="pickLoading" @click="loadRecommendations">加载推荐歌单</v-btn>
            </div>
            <v-alert v-if="pickHint" type="info" density="compact" variant="tonal" class="mt-2">{{ pickHint }}</v-alert>
            <div v-if="pickItems.length" class="ms-pick">
              <div class="ms-pick__bar">
                <v-btn size="x-small" variant="text" @click="toggleAllPicks">{{ allPicked ? '取消全选' : '全选' }}</v-btn>
                <span class="ms-pick__count">已选 {{ selectedPicks.length }} / {{ pickItems.length }}</span>
              </div>
              <div v-for="item in pickItems" :key="item.platform + ':' + item.identifier" class="ms-pick__row">
                <v-checkbox-btn v-model="selectedPicks" :value="pickKey(item)" density="compact" />
                <img v-if="item.cover" class="ms-pick__cover" :src="item.cover" alt="" />
                <div class="ms-pick__info">
                  <a v-if="item.source_url" class="ms-pick__name" :href="item.source_url" target="_blank" rel="noopener">{{ item.name }}</a>
                  <span v-else class="ms-pick__name">{{ item.name }}</span>
                  <span class="ms-pick__meta">{{ item.identifier }}<span v-if="item.track_count"> · {{ item.track_count }} 首</span></span>
                </div>
              </div>
              <div class="ms-pick__actions">
                <v-btn variant="tonal" prepend-icon="mdi-plus" :disabled="!selectedPicks.length" :loading="picking" @click="addPicks(false)">加入歌单列表</v-btn>
                <v-btn color="primary" variant="flat" prepend-icon="mdi-play-circle-outline" :disabled="!selectedPicks.length" :loading="picking" @click="addPicks(true)">加入并立即同步</v-btn>
              </div>
              <p v-if="pickResult" class="ms-hint">{{ pickResult }}</p>
            </div>
            <p v-else-if="pickLoaded" class="ms-hint">没有加载到推荐歌单，换个平台或稍后重试。</p>
          </section>
          <v-divider />

          <section class="ms-section">
            <h3 class="ms-section__title">歌单列表</h3>
            <p class="ms-hint">
              每行一条，<b>直接粘贴歌单链接就能自动识别平台</b>（网易云 / QQ音乐 / Spotify）。
              也可以写 <code>歌单ID:播放列表名</code>（纯数字按网易云），或 <code>qq:123456:名称</code> 指定平台。
              末尾可加 <code>:张三,李四</code> 做 Emby 多用户隔离；<code>#</code> 开头是注释。
            </p>
            <v-textarea v-model="form.playlists" rows="8" auto-grow label="每行一个歌单"
              placeholder="https://music.163.com/playlist?id=2388086885:我喜欢的音乐&#10;qq:8888888888:QQ 精选" />
            <div class="ms-lines">
              <div v-for="line in parsedLines" :key="line.no" :class="['ms-line', line.ok ? '' : 'ms-line--err']">
                <span class="ms-line__no">第 {{ line.no }} 行</span>
                <span class="ms-line__text">{{ line.ok ? (line.label + ' · ' + line.name) : line.error }}</span>
                <span v-if="lineTests[line.no]" class="ms-line__text">{{ lineTests[line.no] }}</span>
                <v-btn v-if="line.ok" size="x-small" variant="text" :loading="!!testing[line.no]"
                  @click="testLine(line)">测试读取</v-btn>
              </div>
              <p v-if="!parsedLines.length" class="ms-hint">列表为空：先粘贴一条歌单再点「测试读取」。</p>
            </div>
            <p class="ms-hint">「测试读取」会真的去平台取一次歌单，返回曲目数与前几首，保存前就能确认配置对不对。</p>
          </section>
        </template>

        <!-- 高级设置：低频项折叠 -->
        <template v-else>
          <section class="ms-section">
            <h3 class="ms-section__title">定时同步</h3>
            <v-text-field v-model="form.cron" placeholder="0 4 * * *"
              hint="五位 cron 表达式，留空表示不定时，只能手动点「立即同步一次」" label="定时周期" persistent-hint />
          </section>
          <v-divider />
          <section class="ms-section">
            <h3 class="ms-section__title">曲库匹配</h3>
            <v-switch v-model="form.exact_match" color="primary" inset>
              <template #label><span class="ms-label">曲目精确匹配</span></template>
            </v-switch>
            <p class="ms-hint">开启（默认）：歌名命中后「歌名 + 专辑名」或「歌名 + 歌手」任一命中即算匹配，专辑优先、同曲多版本取码率最高；关闭：只按歌名模糊匹配，更宽松但可能并入同名不同版本。</p>
          </section>
          <v-divider />
          <section class="ms-section">
            <h3 class="ms-section__title">缺失订阅</h3>
            <v-text-field v-model="form.subscribe_user" label="订阅人" placeholder="歌单订阅"
              hint="写到宿主订阅记录的「用户」栏位，便于在订阅列表里区分来源" persistent-hint />
            <v-text-field v-model.number="form.subscribe_workers" type="number" min="1" max="8" step="1"
              label="订阅并发数" hint="同时搜索 / 识别 / 订阅的条数（1-8）" persistent-hint />
            <p class="ms-hint">订阅走宿主官方音乐接口，插件不指定音乐来源；搜哪些库由「设置 → 音乐元数据源」决定，没启用会订阅失败。</p>
          </section>
          <v-divider />
          <section class="ms-section">
            <h3 class="ms-section__title">QQ 音乐推荐歌单</h3>
            <p class="ms-hint">开启后每轮自动读取 QQ 音乐「推荐歌单」，合并成一个固定播放列表「QQ推荐」并全量替换（旧曲目会被清掉，不会越堆越多）。匿名直连官方接口，不需要 QQ 登录，也不需要额外部署服务；只开这一项时 ncm-api 地址可留空。</p>
            <v-switch v-model="form.qq_recommend_enabled" color="primary" inset>
              <template #label><span class="ms-label">同步 QQ 推荐歌单</span></template>
            </v-switch>
            <div class="ms-row">
              <v-text-field v-model.number="form.qq_recommend_count" type="number" min="1" max="10" step="1"
                :disabled="!form.qq_recommend_enabled" class="ms-row__grow"
                label="每轮取几个推荐歌单" hint="1-10，默认 3" persistent-hint />
              <v-text-field v-model.number="form.qq_recommend_track_limit" type="number" min="1" max="500" step="10"
                :disabled="!form.qq_recommend_enabled" class="ms-row__grow"
                label="每个歌单最多取多少首" hint="1-500，默认 100" persistent-hint />
            </div>
            <p class="ms-hint">推荐歌单常有几百首，QQ 接口限速 1 次 / 5 秒；数量与上限调得越大，一轮同步越久、缺歌清单也越多。</p>
          </section>
          <v-divider />
          <section class="ms-section">
            <h3 class="ms-section__title">网易云登录（仅每日推荐需要）</h3>
            <p class="ms-hint">同步公开歌单不需要登录。下面两个开关每天会新建播放列表，按需开启。</p>
            <div class="ms-login-state">
              <span :class="['ms-chip', loggedIn ? 'ms-chip--ok' : 'ms-chip--muted']">
                <v-icon :icon="loggedIn ? 'mdi-account-music' : 'mdi-account-off'" size="14" />
                {{ loggedIn ? `已登录：${username}` : '未登录' }}
              </span>
              <v-btn size="small" variant="tonal" prepend-icon="mdi-qrcode" :loading="qrLoading" @click="getQrcode">扫码登录</v-btn>
              <v-btn size="small" variant="tonal" color="error" prepend-icon="mdi-logout" :disabled="!loggedIn" @click="logout">退出</v-btn>
            </div>
            <div v-if="qrimg" class="ms-qr"><img :src="qrimg" alt="网易云扫码二维码" /><div class="ms-qr__tip">{{ qrMessage }}</div></div>
            <v-switch v-model="form.wy_daily_list" color="primary" inset>
              <template #label><span class="ms-label">同步每日推荐歌单</span></template>
            </v-switch>
            <v-switch v-model="form.wy_daily_song" color="primary" inset>
              <template #label><span class="ms-label">同步每日推荐歌曲</span></template>
            </v-switch>
          </section>
          <v-divider />
          <section class="ms-section">
            <h3 class="ms-section__title">Spotify 凭据（仅 Spotify 歌单需要）</h3>
            <div class="ms-row">
              <v-text-field v-model="form.spotify_client_id" label="Client ID" class="ms-row__grow" />
              <v-text-field v-model="form.spotify_client_secret" label="Client Secret" class="ms-row__grow" type="password" />
            </div>
            <p class="ms-hint">在 developer.spotify.com/dashboard 创建 App 后取用；只支持公开歌单。</p>
          </section>
        </template>
      </template>
    </div>

    <footer class="ms-foot">
      <v-btn variant="tonal" prepend-icon="mdi-play-circle-outline" :loading="running" @click="runOnce">立即同步一次</v-btn>
      <v-spacer />
      <v-btn variant="text" prepend-icon="mdi-format-list-bulleted" @click="emit('switch')">查看缺失清单</v-btn>
    </footer>
  </section>
</template>

<script setup>
import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'

const props = defineProps({
  initialConfig: { type: Object, default: () => ({}) },
  api: { type: Object, default: () => ({}) },
})
const emit = defineEmits(['save', 'close', 'switch', 'layout'])
emit('layout', { maxWidth: '60rem' })

const PLUGIN = 'plugin/MusicSubscribe'
const DEFAULTS = {
  ncm_api_url: '',
  playlists: '',
  media_server: [],
  cron: '',
  exact_match: true,
  subscribe_user: '歌单订阅',
  subscribe_workers: 2,
  wy_daily_list: false,
  wy_daily_song: false,
  spotify_client_id: '',
  spotify_client_secret: '',
  qq_recommend_enabled: false,
  qq_recommend_count: 3,
  qq_recommend_track_limit: 100,
}

const tab = ref('basic')
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const form = reactive({ ...DEFAULTS })
let baseline = JSON.stringify({ ...DEFAULTS })
const mediaServers = ref([])
const username = ref('')
const loggedIn = computed(() => !!username.value)
const dirty = computed(() => JSON.stringify({ ...form }) !== baseline)

const probeResult = ref(null)
const probing = ref(false)
const checkResult = ref(null)
const checking = ref(false)
const running = ref(false)
const lineTests = reactive({})
const testing = reactive({})
const qrimg = ref('')
const qrMessage = ref('')
const qrLoading = ref(false)
let qrKey = ''
let qrTimer = null
let runTimer = null

// 推荐歌单勾选
const pickPlatforms = [
  { title: 'QQ音乐', value: 'qq' },
  { title: '网易云', value: 'netease' },
]
const pickPlatform = ref('qq')
const pickLimit = ref(10)
const pickItems = ref([])
const selectedPicks = ref([])
const pickLoading = ref(false)
const pickLoaded = ref(false)
const pickHint = ref('')
const pickResult = ref('')
const picking = ref(false)
const allPicked = computed(() => pickItems.value.length > 0 && selectedPicks.value.length === pickItems.value.length)

function call(method, path, data) {
  const fn = props?.api?.[method]
  if (typeof fn !== 'function') throw new Error('API 不可用')
  return data === undefined ? fn(path) : fn(path, data)
}

function pickKnown(raw) {
  const out = {}
  Object.keys(DEFAULTS).forEach(k => {
    if (raw[k] !== undefined && raw[k] !== null) out[k] = raw[k]
  })
  return out
}

function inspectLine(line) {
  const LABELS = { netease: '网易云', qq: 'QQ音乐', spotify: 'Spotify' }
  let platform = '', name = '', error = ''
  if (line.includes('|')) {
    const parts = line.split('|')
    const key = (parts[0] || '').trim().toLowerCase()
    const alias = { '163': 'netease', 'netease': 'netease', '网易云': 'netease', 'qq': 'qq', 'qqmusic': 'qq', 'qq音乐': 'qq', 'spotify': 'spotify' }
    platform = alias[key] || ''
    name = (parts[2] || '').split(':')[0].trim()
    if (!platform) error = '该平台不支持或写法不对（已下线酷狗 / 酷我 / 咪咕）'
    else if (parts.length < 3 || !name) error = '格式不对：平台|标识符|播放列表名'
  } else if (/^https?:\/\//i.test(line)) {
    if (/163\.com/i.test(line)) platform = 'netease'
    else if (/qq\.com/i.test(line)) platform = 'qq'
    else if (/spotify\.com/i.test(line)) platform = 'spotify'
    const tail = line.match(/(?:id=\d+|\/playlist\/[A-Za-z0-9]+)[:：\s]+(.+)$/)
    name = tail ? tail[1].split(/[:：]/)[0].trim() : '(用平台歌单名)'
    if (!platform) error = '认不出链接属于哪个平台（支持网易云 / QQ音乐 / Spotify）'
  } else {
    const m = line.match(/^([A-Za-z\u4e00-\u9fff]+)\s*[:：]\s*(.+)$/)
    if (m) {
      const key = m[1].toLowerCase()
      const alias = { '163': 'netease', 'netease': 'netease', '网易云': 'netease', 'qq': 'qq', 'qqmusic': 'qq', 'qq音乐': 'qq', 'spotify': 'spotify', 'spot': 'spotify' }
      platform = alias[key] || ''
      if (platform) name = m[2].split(/[:：]/)[0].trim()
    }
    if (!platform) {
      const parts = line.split(/[:：]/)
      if (/^\d+$/.test((parts[0] || '').trim())) platform = 'netease'
      name = (parts[1] || '').trim()
    }
    if (!platform) error = '认不出平台：请在开头写 qq: / spotify:，或直接粘贴歌单链接'
    else if (!name) error = '缺少播放列表名：在 ID 或链接后加「:名称」'
  }
  return { ok: !error, label: LABELS[platform] || platform, name, error }
}

const parsedLines = computed(() => {
  const out = []
  String(form.playlists || '').split('\n').forEach((raw, i) => {
    const text = raw.trim()
    if (!text || text.startsWith('#')) return
    out.push({ no: i + 1, text, ...inspectLine(text) })
  })
  return out
})

async function loadStatus() {
  loading.value = true
  error.value = ''
  try {
    const res = await call('get', `${PLUGIN}/status`)
    const conf = res?.config || {}
    Object.assign(form, { ...DEFAULTS }, props.initialConfig && Object.keys(props.initialConfig).length
      ? { ...conf, ...pickKnown(props.initialConfig) }
      : conf)
    form.media_server = Array.isArray(form.media_server) ? form.media_server : []
    baseline = JSON.stringify({ ...form })
    mediaServers.value = Array.isArray(res?.media_servers) ? res.media_servers : []
    username.value = res?.username || ''
    running.value = !!res?.running
  } catch (e) {
    error.value = '加载插件状态失败：' + (e?.message || e)
  } finally {
    loading.value = false
  }
}

async function save() {
  saving.value = true
  error.value = ''
  try {
    emit('save', JSON.parse(JSON.stringify(form)))
    baseline = JSON.stringify({ ...form })
  } catch (e) {
    error.value = '保存失败：' + (e?.message || e)
  } finally {
    saving.value = false
  }
}

async function probe() {
  probing.value = true
  probeResult.value = null
  try {
    probeResult.value = await call('get', `${PLUGIN}/probe?api_url=${encodeURIComponent(form.ncm_api_url || '')}`)
  } catch (e) {
    probeResult.value = { code: 1, message: '探测失败：' + (e?.message || e) }
  } finally {
    probing.value = false
  }
}

async function runCheck() {
  checking.value = true
  error.value = ''
  try {
    const res = await call('get', `${PLUGIN}/check`)
    checkResult.value = res?.code === 0 ? res : null
    if (res?.code !== 0) error.value = res?.message || '自检失败'
    else if (!res.ready) error.value = '自检发现阻塞项，按上面红字提示修改后再保存 / 运行。'
  } catch (e) {
    error.value = '自检失败：' + (e?.message || e)
  } finally {
    checking.value = false
  }
}

async function testLine(line) {
  testing[line.no] = true
  try {
    const res = await call('post', `${PLUGIN}/playlists/test`, { line: line.text })
    lineTests[line.no] = res?.code === 0
      ? `✓ ${res.message}${res.sample?.length ? '：' + res.sample.join('、') : ''}`
      : `✗ ${res.message}${res.hint ? '（' + res.hint + '）' : ''}`
  } catch (e) {
    lineTests[line.no] = '✗ 测试失败：' + (e?.message || e)
  } finally {
    testing[line.no] = false
  }
}

function pollRun() {
  let tries = 0
  const poll = async () => {
    try {
      const st = await call('get', `${PLUGIN}/status`)
      if (!st?.running || tries++ > 60) {
        running.value = false
        runTimer = null
        return
      }
    } catch (e) {
      running.value = false
      runTimer = null
      return
    }
    runTimer = setTimeout(poll, 3000)
  }
  runTimer = setTimeout(poll, 3500)
}

async function runOnce() {
  running.value = true
  error.value = ''
  try {
    const res = await call('post', `${PLUGIN}/run`)
    if (res?.code !== 0) {
      error.value = res?.message || '触发失败'
      running.value = false
      return
    }
    pollRun()
  } catch (e) {
    error.value = '触发同步失败：' + (e?.message || e)
    running.value = false
  }
}

function pickKey(item) { return `${item.platform}:${item.identifier}` }

async function loadRecommendations() {
  pickLoading.value = true
  pickLoaded.value = false
  pickHint.value = ''
  pickResult.value = ''
  pickItems.value = []
  selectedPicks.value = []
  try {
    const q = `platform=${encodeURIComponent(pickPlatform.value)}&limit=${pickLimit.value || 10}`
    const res = await call('get', `${PLUGIN}/recommendations?${q}`)
    if (res?.code !== 0) {
      pickHint.value = [res?.message, res?.hint].filter(Boolean).join(' · ')
    } else {
      pickItems.value = Array.isArray(res.items) ? res.items : []
      pickHint.value = res.hint || ''
      pickLoaded.value = true
    }
  } catch (e) {
    pickHint.value = '加载推荐歌单失败：' + (e?.message || e)
  } finally {
    pickLoading.value = false
  }
}

function toggleAllPicks() {
  selectedPicks.value = allPicked.value ? [] : pickItems.value.map(pickKey)
}

async function addPicks(run) {
  picking.value = true
  pickResult.value = ''
  try {
    const chosen = pickItems.value.filter(i => selectedPicks.value.includes(pickKey(i)))
    const items = chosen.map(i => ({ platform: i.platform, identifier: i.identifier, name: i.name }))
    const res = await call('post', `${PLUGIN}/recommendations/add`, { items, run: !!run })
    pickResult.value = res?.message || (res?.code === 0 ? '已加入' : '加入失败')
    if (res?.code !== 0) return
    // 后端已经写入宿主配置，前端同步刷新，避免「有改动未保存」或旧值覆盖。
    form.playlists = res.playlists || form.playlists
    baseline = JSON.stringify({ ...form })
    if (res.run) {
      running.value = true
      pollRun()
    } else if (res.run_message) {
      pickResult.value += '；' + res.run_message
    }
  } catch (e) {
    pickResult.value = '加入失败：' + (e?.message || e)
  } finally {
    picking.value = false
  }
}

function stopQrPoll() {
  if (qrTimer) { clearInterval(qrTimer); qrTimer = null }
}

async function getQrcode() {
  qrLoading.value = true
  stopQrPoll()
  try {
    const res = await call('post', `${PLUGIN}/qrcode`)
    if (res?.code !== 0) { qrMessage.value = res?.message || '获取二维码失败'; return }
    qrimg.value = res.qrimg || ''
    qrKey = res.key || ''
    qrMessage.value = res.message || '请使用网易云音乐 App 扫码'
    qrTimer = setInterval(async () => {
      try {
        const st = await call('get', `${PLUGIN}/qrcode/status?key=${encodeURIComponent(qrKey)}`)
        qrMessage.value = st?.message || ''
        if (st?.logged_in) {
          username.value = st.username || ''
          stopQrPoll()
          qrimg.value = ''
        }
      } catch (e) { stopQrPoll() }
    }, 2500)
  } catch (e) {
    qrMessage.value = '获取二维码失败：' + (e?.message || e)
  } finally {
    qrLoading.value = false
  }
}

async function logout() {
  try {
    await call('post', `${PLUGIN}/logout`)
    username.value = ''
    qrimg.value = ''
    stopQrPoll()
  } catch (e) { error.value = '退出登录失败：' + (e?.message || e) }
}

onMounted(loadStatus)
onUnmounted(() => {
  stopQrPoll()
  if (runTimer) clearTimeout(runTimer)
})
</script>

<style scoped>
.ms-config {
  display: flex;
  flex-direction: column;
  min-height: 0;
  background: rgb(var(--v-theme-surface));
  color: rgba(var(--v-theme-on-surface), 0.92);
}

.ms-head {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 16px 10px;
}

.ms-head__brand {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.ms-head__logo {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: rgba(var(--v-theme-primary), 0.14);
  color: rgb(var(--v-theme-primary));
}

.ms-head__crumbs {
  display: flex;
  align-items: center;
  gap: 2px;
  font-size: 0.72rem;
  color: rgba(var(--v-theme-on-surface), 0.5);
}

.ms-head__title {
  margin: 0;
  font-size: 1.05rem;
  font-weight: 700;
  line-height: 1.2;
}

.ms-head__actions {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
  flex-wrap: wrap;
  justify-content: flex-end;
}

.ms-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 9px;
  border-radius: 999px;
  font-size: 0.75rem;
  line-height: 1.4;
  white-space: nowrap;
}

.ms-chip--ok {
  background: rgba(var(--v-theme-success), 0.14);
  color: rgb(var(--v-theme-success));
}

.ms-chip--muted {
  background: rgba(var(--v-theme-on-surface), 0.08);
  color: rgba(var(--v-theme-on-surface), 0.6);
}

.ms-chip--warn {
  background: rgba(var(--v-theme-warning), 0.16);
  color: rgb(var(--v-theme-warning));
}

.ms-chip--err {
  background: rgba(var(--v-theme-error), 0.14);
  color: rgb(var(--v-theme-error));
}

.ms-body {
  flex: 1 1 auto;
  min-height: 0;
  overflow: auto;
  padding: 4px 0 8px;
}

.ms-section {
  padding: 16px;
}

.ms-section__title {
  margin: 0 0 12px;
  font-size: 0.9rem;
  font-weight: 700;
}

.ms-label {
  font-size: 0.9rem;
}

.ms-hint {
  margin: 6px 0 0;
  font-size: 0.78rem;
  line-height: 1.6;
  color: rgba(var(--v-theme-on-surface), 0.55);
}

.ms-hint code {
  padding: 1px 5px;
  border-radius: 4px;
  background: rgba(var(--v-theme-on-surface), 0.08);
  font-size: 0.76rem;
}

.ms-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}

.ms-row__grow {
  flex: 1 1 auto;
}

.ms-row__btn {
  flex: 0 0 auto;
  margin-top: 6px;
}

.ms-login-state {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 12px;
  flex-wrap: wrap;
}

.ms-qr {
  margin-top: 14px;
  padding: 12px;
  border: 1px solid rgba(var(--v-theme-on-surface), 0.12);
  border-radius: 12px;
  text-align: center;
}

.ms-qr img {
  width: 180px;
  height: 180px;
  object-fit: contain;
}

.ms-qr__tip {
  margin-top: 8px;
  font-size: 0.8rem;
  color: rgba(var(--v-theme-on-surface), 0.65);
}

.ms-stats {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(110px, 1fr));
  gap: 10px;
  margin-bottom: 12px;
}

.ms-stat {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 10px 12px;
  border: 1px solid rgba(var(--v-theme-on-surface), 0.1);
  border-radius: 10px;
}

.ms-stat__num {
  font-size: 1.15rem;
  font-weight: 700;
}

.ms-stat__label {
  font-size: 0.75rem;
  color: rgba(var(--v-theme-on-surface), 0.55);
}

.ms-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.82rem;
}

.ms-table th,
.ms-table td {
  padding: 7px 8px;
  border-bottom: 1px solid rgba(var(--v-theme-on-surface), 0.1);
  text-align: left;
}

.ms-table th {
  font-weight: 700;
  color: rgba(var(--v-theme-on-surface), 0.6);
}

.ms-table .num {
  text-align: right;
}

.ms-table__note {
  margin-left: 6px;
  font-size: 0.75rem;
  color: rgba(var(--v-theme-on-surface), 0.55);
}

.ms-foot {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 16px;
  border-top: 1px solid rgba(var(--v-theme-on-surface), 0.1);
  flex-wrap: wrap;
}

.ms-platforms {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 8px;
}

.ms-platform {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px 10px;
  border: 1px solid rgba(var(--v-theme-on-surface), 0.1);
  border-radius: 10px;
}

.ms-platform--ok {
  border-color: rgba(var(--v-theme-success), 0.4);
}

.ms-platform--off {
  opacity: 0.7;
}

.ms-platform__name {
  font-weight: 600;
  font-size: 0.85rem;
}

.ms-platform__state {
  font-size: 0.74rem;
  color: rgba(var(--v-theme-on-surface), 0.55);
}

.ms-platform--ok .ms-platform__state {
  color: rgb(var(--v-theme-success));
}

.ms-check { display: grid; gap: 8px; margin-top: 12px; }
.ms-check__row { display: flex; gap: 10px; align-items: flex-start; padding: 8px 10px; border: 0.5px solid var(--color-border-tertiary); border-radius: 8px; font-size: 12px; }
.ms-check__state { flex: none; width: 7px; height: 7px; border-radius: 50%; margin-top: 6px; background: #888780; }
.ms-check--ok .ms-check__state { background: #3B6D11; }
.ms-check--warn .ms-check__state { background: #BA7517; }
.ms-check--error .ms-check__state { background: #A32D2D; }
.ms-check__title { font-weight: 500; min-width: 92px; }
.ms-check__hint { color: var(--color-text-secondary); font-size: 11.5px; }
.ms-lines { display: grid; gap: 6px; margin-top: 10px; }
.ms-line { display: flex; gap: 8px; align-items: center; font-size: 12px; padding: 6px 8px; border-radius: 6px; background: var(--color-background-secondary); }
.ms-line--err { background: #FCEBEB; color: #791F1F; }
.ms-line__no { flex: none; color: var(--color-text-tertiary); }
.ms-line__text { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.ms-pick { display: grid; gap: 6px; margin-top: 12px; padding: 10px; border: 1px solid rgba(var(--v-theme-on-surface), 0.1); border-radius: 10px; }
.ms-pick__bar { display: flex; align-items: center; justify-content: space-between; }
.ms-pick__count { font-size: 0.78rem; color: rgba(var(--v-theme-on-surface), 0.6); }
.ms-pick__row { display: flex; align-items: center; gap: 8px; padding: 4px 6px; border-radius: 6px; }
.ms-pick__row:hover { background: var(--color-background-secondary); }
.ms-pick__cover { width: 34px; height: 34px; border-radius: 4px; object-fit: cover; flex: none; }
.ms-pick__info { display: flex; flex-direction: column; min-width: 0; }
.ms-pick__name { font-size: 0.85rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: inherit; }
.ms-pick__meta { font-size: 0.72rem; color: rgba(var(--v-theme-on-surface), 0.55); }
.ms-pick__actions { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 4px; }
</style>

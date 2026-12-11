import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { _ as _export_sfc } from './_plugin-vue_export-helper-pcqpp-6-.js';

const {resolveComponent:_resolveComponent,createVNode:_createVNode,createElementVNode:_createElementVNode,openBlock:_openBlock,createElementBlock:_createElementBlock,createCommentVNode:_createCommentVNode,createTextVNode:_createTextVNode,withCtx:_withCtx,toDisplayString:_toDisplayString,createBlock:_createBlock,renderList:_renderList,Fragment:_Fragment,normalizeClass:_normalizeClass} = await importShared('vue');


const _hoisted_1 = { class: "ms-config" };
const _hoisted_2 = { class: "ms-head" };
const _hoisted_3 = { class: "ms-head__brand" };
const _hoisted_4 = { class: "ms-head__logo" };
const _hoisted_5 = { class: "ms-head__identity" };
const _hoisted_6 = { class: "ms-head__crumbs" };
const _hoisted_7 = { class: "ms-head__actions" };
const _hoisted_8 = {
  key: 0,
  class: "ms-chip ms-chip--warn"
};
const _hoisted_9 = { class: "ms-body" };
const _hoisted_10 = { class: "ms-section" };
const _hoisted_11 = { class: "ms-row" };
const _hoisted_12 = { class: "ms-section" };
const _hoisted_13 = {
  key: 0,
  class: "ms-check"
};
const _hoisted_14 = { class: "ms-check__title" };
const _hoisted_15 = { class: "ms-check__text" };
const _hoisted_16 = {
  key: 0,
  class: "ms-check__hint"
};
const _hoisted_17 = { class: "ms-section" };
const _hoisted_18 = { class: "ms-row" };
const _hoisted_19 = {
  key: 1,
  class: "ms-pick"
};
const _hoisted_20 = { class: "ms-pick__bar" };
const _hoisted_21 = { class: "ms-pick__count" };
const _hoisted_22 = ["src"];
const _hoisted_23 = { class: "ms-pick__info" };
const _hoisted_24 = ["href"];
const _hoisted_25 = {
  key: 1,
  class: "ms-pick__name"
};
const _hoisted_26 = { class: "ms-pick__meta" };
const _hoisted_27 = { key: 0 };
const _hoisted_28 = { class: "ms-pick__actions" };
const _hoisted_29 = {
  key: 0,
  class: "ms-hint"
};
const _hoisted_30 = {
  key: 2,
  class: "ms-hint"
};
const _hoisted_31 = { class: "ms-section" };
const _hoisted_32 = { class: "ms-lines" };
const _hoisted_33 = { class: "ms-line__no" };
const _hoisted_34 = { class: "ms-line__text" };
const _hoisted_35 = {
  key: 0,
  class: "ms-line__text"
};
const _hoisted_36 = {
  key: 0,
  class: "ms-hint"
};
const _hoisted_37 = { class: "ms-section" };
const _hoisted_38 = { class: "ms-section" };
const _hoisted_39 = { class: "ms-section" };
const _hoisted_40 = { class: "ms-section" };
const _hoisted_41 = { class: "ms-row" };
const _hoisted_42 = { class: "ms-section" };
const _hoisted_43 = { class: "ms-login-state" };
const _hoisted_44 = {
  key: 0,
  class: "ms-qr"
};
const _hoisted_45 = ["src"];
const _hoisted_46 = { class: "ms-qr__tip" };
const _hoisted_47 = { class: "ms-section" };
const _hoisted_48 = { class: "ms-row" };
const _hoisted_49 = { class: "ms-foot" };

const {computed,onMounted,onUnmounted,reactive,ref} = await importShared('vue');


const PLUGIN = 'plugin/MusicSubscribe';

const _sfc_main = {
  __name: 'Config',
  props: {
  initialConfig: { type: Object, default: () => ({}) },
  api: { type: Object, default: () => ({}) },
},
  emits: ['save', 'close', 'switch', 'layout'],
  setup(__props, { emit: __emit }) {

const props = __props;
const emit = __emit;
emit('layout', { maxWidth: '60rem' });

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
};

const tab = ref('basic');
const loading = ref(true);
const saving = ref(false);
const error = ref('');
const form = reactive({ ...DEFAULTS });
let baseline = JSON.stringify({ ...DEFAULTS });
const mediaServers = ref([]);
const username = ref('');
const loggedIn = computed(() => !!username.value);
const dirty = computed(() => JSON.stringify({ ...form }) !== baseline);

const probeResult = ref(null);
const probing = ref(false);
const checkResult = ref(null);
const checking = ref(false);
const running = ref(false);
const lineTests = reactive({});
const testing = reactive({});
const qrimg = ref('');
const qrMessage = ref('');
const qrLoading = ref(false);
let qrKey = '';
let qrTimer = null;
let runTimer = null;

// 推荐歌单勾选
const pickPlatforms = [
  { title: 'QQ音乐', value: 'qq' },
  { title: '网易云', value: 'netease' },
];
const pickPlatform = ref('qq');
const pickLimit = ref(10);
const pickItems = ref([]);
const selectedPicks = ref([]);
const pickLoading = ref(false);
const pickLoaded = ref(false);
const pickHint = ref('');
const pickResult = ref('');
const picking = ref(false);
const allPicked = computed(() => pickItems.value.length > 0 && selectedPicks.value.length === pickItems.value.length);

function call(method, path, data) {
  const fn = props?.api?.[method];
  if (typeof fn !== 'function') throw new Error('API 不可用')
  return data === undefined ? fn(path) : fn(path, data)
}

function pickKnown(raw) {
  const out = {};
  Object.keys(DEFAULTS).forEach(k => {
    if (raw[k] !== undefined && raw[k] !== null) out[k] = raw[k];
  });
  return out
}

function inspectLine(line) {
  const LABELS = { netease: '网易云', qq: 'QQ音乐', spotify: 'Spotify' };
  let platform = '', name = '', error = '';
  if (line.includes('|')) {
    const parts = line.split('|');
    const key = (parts[0] || '').trim().toLowerCase();
    const alias = { '163': 'netease', 'netease': 'netease', '网易云': 'netease', 'qq': 'qq', 'qqmusic': 'qq', 'qq音乐': 'qq', 'spotify': 'spotify' };
    platform = alias[key] || '';
    name = (parts[2] || '').split(':')[0].trim();
    if (!platform) error = '该平台不支持或写法不对（已下线酷狗 / 酷我 / 咪咕）';
    else if (parts.length < 3 || !name) error = '格式不对：平台|标识符|播放列表名';
  } else if (/^https?:\/\//i.test(line)) {
    if (/163\.com/i.test(line)) platform = 'netease';
    else if (/qq\.com/i.test(line)) platform = 'qq';
    else if (/spotify\.com/i.test(line)) platform = 'spotify';
    const tail = line.match(/(?:id=\d+|\/playlist\/[A-Za-z0-9]+)[:：\s]+(.+)$/);
    name = tail ? tail[1].split(/[:：]/)[0].trim() : '(用平台歌单名)';
    if (!platform) error = '认不出链接属于哪个平台（支持网易云 / QQ音乐 / Spotify）';
  } else {
    const m = line.match(/^([A-Za-z\u4e00-\u9fff]+)\s*[:：]\s*(.+)$/);
    if (m) {
      const key = m[1].toLowerCase();
      const alias = { '163': 'netease', 'netease': 'netease', '网易云': 'netease', 'qq': 'qq', 'qqmusic': 'qq', 'qq音乐': 'qq', 'spotify': 'spotify', 'spot': 'spotify' };
      platform = alias[key] || '';
      if (platform) name = m[2].split(/[:：]/)[0].trim();
    }
    if (!platform) {
      const parts = line.split(/[:：]/);
      if (/^\d+$/.test((parts[0] || '').trim())) platform = 'netease';
      name = (parts[1] || '').trim();
    }
    if (!platform) error = '认不出平台：请在开头写 qq: / spotify:，或直接粘贴歌单链接';
    else if (!name) error = '缺少播放列表名：在 ID 或链接后加「:名称」';
  }
  return { ok: !error, label: LABELS[platform] || platform, name, error }
}

const parsedLines = computed(() => {
  const out = [];
  String(form.playlists || '').split('\n').forEach((raw, i) => {
    const text = raw.trim();
    if (!text || text.startsWith('#')) return
    out.push({ no: i + 1, text, ...inspectLine(text) });
  });
  return out
});

async function loadStatus() {
  loading.value = true;
  error.value = '';
  try {
    const res = await call('get', `${PLUGIN}/status`);
    const conf = res?.config || {};
    Object.assign(form, { ...DEFAULTS }, props.initialConfig && Object.keys(props.initialConfig).length
      ? { ...conf, ...pickKnown(props.initialConfig) }
      : conf);
    form.media_server = Array.isArray(form.media_server) ? form.media_server : [];
    baseline = JSON.stringify({ ...form });
    mediaServers.value = Array.isArray(res?.media_servers) ? res.media_servers : [];
    username.value = res?.username || '';
    running.value = !!res?.running;
  } catch (e) {
    error.value = '加载插件状态失败：' + (e?.message || e);
  } finally {
    loading.value = false;
  }
}

async function save() {
  saving.value = true;
  error.value = '';
  try {
    emit('save', JSON.parse(JSON.stringify(form)));
    baseline = JSON.stringify({ ...form });
  } catch (e) {
    error.value = '保存失败：' + (e?.message || e);
  } finally {
    saving.value = false;
  }
}

async function probe() {
  probing.value = true;
  probeResult.value = null;
  try {
    probeResult.value = await call('get', `${PLUGIN}/probe?api_url=${encodeURIComponent(form.ncm_api_url || '')}`);
  } catch (e) {
    probeResult.value = { code: 1, message: '探测失败：' + (e?.message || e) };
  } finally {
    probing.value = false;
  }
}

async function runCheck() {
  checking.value = true;
  error.value = '';
  try {
    const res = await call('get', `${PLUGIN}/check`);
    checkResult.value = res?.code === 0 ? res : null;
    if (res?.code !== 0) error.value = res?.message || '自检失败';
    else if (!res.ready) error.value = '自检发现阻塞项，按上面红字提示修改后再保存 / 运行。';
  } catch (e) {
    error.value = '自检失败：' + (e?.message || e);
  } finally {
    checking.value = false;
  }
}

async function testLine(line) {
  testing[line.no] = true;
  try {
    const res = await call('post', `${PLUGIN}/playlists/test`, { line: line.text });
    lineTests[line.no] = res?.code === 0
      ? `✓ ${res.message}${res.sample?.length ? '：' + res.sample.join('、') : ''}`
      : `✗ ${res.message}${res.hint ? '（' + res.hint + '）' : ''}`;
  } catch (e) {
    lineTests[line.no] = '✗ 测试失败：' + (e?.message || e);
  } finally {
    testing[line.no] = false;
  }
}

function pollRun() {
  let tries = 0;
  const poll = async () => {
    try {
      const st = await call('get', `${PLUGIN}/status`);
      if (!st?.running || tries++ > 60) {
        running.value = false;
        runTimer = null;
        return
      }
    } catch (e) {
      running.value = false;
      runTimer = null;
      return
    }
    runTimer = setTimeout(poll, 3000);
  };
  runTimer = setTimeout(poll, 3500);
}

async function runOnce() {
  running.value = true;
  error.value = '';
  try {
    const res = await call('post', `${PLUGIN}/run`);
    if (res?.code !== 0) {
      error.value = res?.message || '触发失败';
      running.value = false;
      return
    }
    pollRun();
  } catch (e) {
    error.value = '触发同步失败：' + (e?.message || e);
    running.value = false;
  }
}

function pickKey(item) { return `${item.platform}:${item.identifier}` }

async function loadRecommendations() {
  pickLoading.value = true;
  pickLoaded.value = false;
  pickHint.value = '';
  pickResult.value = '';
  pickItems.value = [];
  selectedPicks.value = [];
  try {
    const q = `platform=${encodeURIComponent(pickPlatform.value)}&limit=${pickLimit.value || 10}`;
    const res = await call('get', `${PLUGIN}/recommendations?${q}`);
    if (res?.code !== 0) {
      pickHint.value = [res?.message, res?.hint].filter(Boolean).join(' · ');
    } else {
      pickItems.value = Array.isArray(res.items) ? res.items : [];
      pickHint.value = res.hint || '';
      pickLoaded.value = true;
    }
  } catch (e) {
    pickHint.value = '加载推荐歌单失败：' + (e?.message || e);
  } finally {
    pickLoading.value = false;
  }
}

function toggleAllPicks() {
  selectedPicks.value = allPicked.value ? [] : pickItems.value.map(pickKey);
}

async function addPicks(run) {
  picking.value = true;
  pickResult.value = '';
  try {
    const chosen = pickItems.value.filter(i => selectedPicks.value.includes(pickKey(i)));
    const items = chosen.map(i => ({ platform: i.platform, identifier: i.identifier, name: i.name }));
    const res = await call('post', `${PLUGIN}/recommendations/add`, { items, run: !!run });
    pickResult.value = res?.message || (res?.code === 0 ? '已加入' : '加入失败');
    if (res?.code !== 0) return
    // 后端已经写入宿主配置，前端同步刷新，避免「有改动未保存」或旧值覆盖。
    form.playlists = res.playlists || form.playlists;
    baseline = JSON.stringify({ ...form });
    if (res.run) {
      running.value = true;
      pollRun();
    } else if (res.run_message) {
      pickResult.value += '；' + res.run_message;
    }
  } catch (e) {
    pickResult.value = '加入失败：' + (e?.message || e);
  } finally {
    picking.value = false;
  }
}

function stopQrPoll() {
  if (qrTimer) { clearInterval(qrTimer); qrTimer = null; }
}

async function getQrcode() {
  qrLoading.value = true;
  stopQrPoll();
  try {
    const res = await call('post', `${PLUGIN}/qrcode`);
    if (res?.code !== 0) { qrMessage.value = res?.message || '获取二维码失败'; return }
    qrimg.value = res.qrimg || '';
    qrKey = res.key || '';
    qrMessage.value = res.message || '请使用网易云音乐 App 扫码';
    qrTimer = setInterval(async () => {
      try {
        const st = await call('get', `${PLUGIN}/qrcode/status?key=${encodeURIComponent(qrKey)}`);
        qrMessage.value = st?.message || '';
        if (st?.logged_in) {
          username.value = st.username || '';
          stopQrPoll();
          qrimg.value = '';
        }
      } catch (e) { stopQrPoll(); }
    }, 2500);
  } catch (e) {
    qrMessage.value = '获取二维码失败：' + (e?.message || e);
  } finally {
    qrLoading.value = false;
  }
}

async function logout() {
  try {
    await call('post', `${PLUGIN}/logout`);
    username.value = '';
    qrimg.value = '';
    stopQrPoll();
  } catch (e) { error.value = '退出登录失败：' + (e?.message || e); }
}

onMounted(loadStatus);
onUnmounted(() => {
  stopQrPoll();
  if (runTimer) clearTimeout(runTimer);
});

return (_ctx, _cache) => {
  const _component_v_icon = _resolveComponent("v-icon");
  const _component_v_btn = _resolveComponent("v-btn");
  const _component_v_tab = _resolveComponent("v-tab");
  const _component_v_tabs = _resolveComponent("v-tabs");
  const _component_v_alert = _resolveComponent("v-alert");
  const _component_v_skeleton_loader = _resolveComponent("v-skeleton-loader");
  const _component_v_text_field = _resolveComponent("v-text-field");
  const _component_v_select = _resolveComponent("v-select");
  const _component_v_divider = _resolveComponent("v-divider");
  const _component_v_checkbox_btn = _resolveComponent("v-checkbox-btn");
  const _component_v_textarea = _resolveComponent("v-textarea");
  const _component_v_switch = _resolveComponent("v-switch");
  const _component_v_spacer = _resolveComponent("v-spacer");

  return (_openBlock(), _createElementBlock("section", _hoisted_1, [
    _createElementVNode("header", _hoisted_2, [
      _createElementVNode("div", _hoisted_3, [
        _createElementVNode("div", _hoisted_4, [
          _createVNode(_component_v_icon, {
            icon: "mdi-music-note",
            size: "20"
          })
        ]),
        _createElementVNode("div", _hoisted_5, [
          _createElementVNode("div", _hoisted_6, [
            _cache[22] || (_cache[22] = _createElementVNode("span", null, "MoviePilot", -1)),
            _createVNode(_component_v_icon, {
              icon: "mdi-chevron-right",
              size: "13"
            }),
            _cache[23] || (_cache[23] = _createElementVNode("span", null, "插件", -1))
          ]),
          _cache[24] || (_cache[24] = _createElementVNode("h1", { class: "ms-head__title" }, "歌单同步与订阅", -1))
        ])
      ]),
      _createElementVNode("div", _hoisted_7, [
        _cache[26] || (_cache[26] = _createElementVNode("span", { class: "ms-chip ms-chip--muted" }, "同步歌单 · 订阅缺歌", -1)),
        (dirty.value)
          ? (_openBlock(), _createElementBlock("span", _hoisted_8, "有改动未保存"))
          : _createCommentVNode("", true),
        _createVNode(_component_v_btn, {
          class: "ms-head__save",
          color: "primary",
          variant: "flat",
          "prepend-icon": "mdi-content-save-outline",
          loading: saving.value,
          onClick: save
        }, {
          default: _withCtx(() => [...(_cache[25] || (_cache[25] = [
            _createTextVNode("保存", -1)
          ]))]),
          _: 1
        }, 8, ["loading"]),
        _createVNode(_component_v_btn, {
          icon: "mdi-close",
          size: "small",
          variant: "text",
          "aria-label": '关闭',
          onClick: _cache[0] || (_cache[0] = $event => (emit('close')))
        })
      ])
    ]),
    _createVNode(_component_v_tabs, {
      modelValue: tab.value,
      "onUpdate:modelValue": _cache[1] || (_cache[1] = $event => ((tab).value = $event)),
      color: "primary",
      density: "compact"
    }, {
      default: _withCtx(() => [
        _createVNode(_component_v_tab, { value: "basic" }, {
          default: _withCtx(() => [...(_cache[27] || (_cache[27] = [
            _createTextVNode("基本设置", -1)
          ]))]),
          _: 1
        }),
        _createVNode(_component_v_tab, { value: "playlists" }, {
          default: _withCtx(() => [...(_cache[28] || (_cache[28] = [
            _createTextVNode("歌单列表", -1)
          ]))]),
          _: 1
        }),
        _createVNode(_component_v_tab, { value: "advanced" }, {
          default: _withCtx(() => [...(_cache[29] || (_cache[29] = [
            _createTextVNode("高级设置", -1)
          ]))]),
          _: 1
        })
      ]),
      _: 1
    }, 8, ["modelValue"]),
    (error.value)
      ? (_openBlock(), _createBlock(_component_v_alert, {
          key: 0,
          class: "ma-3 mb-0",
          density: "compact",
          type: "warning",
          variant: "tonal"
        }, {
          default: _withCtx(() => [
            _createTextVNode(_toDisplayString(error.value), 1)
          ]),
          _: 1
        }))
      : _createCommentVNode("", true),
    _createElementVNode("div", _hoisted_9, [
      (loading.value)
        ? (_openBlock(), _createBlock(_component_v_skeleton_loader, {
            key: 0,
            type: "article, article"
          }))
        : (_openBlock(), _createElementBlock(_Fragment, { key: 1 }, [
            (tab.value === 'basic')
              ? (_openBlock(), _createElementBlock(_Fragment, { key: 0 }, [
                  _createElementVNode("section", _hoisted_10, [
                    _cache[31] || (_cache[31] = _createElementVNode("h3", { class: "ms-section__title" }, "首次使用只需 3 步", -1)),
                    _cache[32] || (_cache[32] = _createElementVNode("p", { class: "ms-hint" }, " ① 填 ncm-api 地址 → ② 选媒体服务器 → ③ 到「歌单列表」粘贴歌单链接。 插件做两件事：把歌单同步成 Plex / Emby 播放列表，把曲库里缺的歌汇总成订阅清单， 由你决定按歌曲、专辑或整单订阅。 ", -1)),
                    _createElementVNode("div", _hoisted_11, [
                      _createVNode(_component_v_text_field, {
                        modelValue: form.ncm_api_url,
                        "onUpdate:modelValue": _cache[2] || (_cache[2] = $event => ((form.ncm_api_url) = $event)),
                        class: "ms-row__grow",
                        label: "ncm-api 服务地址",
                        placeholder: "http://192.168.1.100:1630"
                      }, null, 8, ["modelValue"]),
                      _createVNode(_component_v_btn, {
                        class: "ms-row__btn",
                        variant: "tonal",
                        loading: probing.value,
                        onClick: probe
                      }, {
                        default: _withCtx(() => [...(_cache[30] || (_cache[30] = [
                          _createTextVNode("探测连通性", -1)
                        ]))]),
                        _: 1
                      }, 8, ["loading"])
                    ]),
                    _cache[33] || (_cache[33] = _createElementVNode("p", { class: "ms-hint" }, "网易云的取数与登录都通过本地 ncm-api 容器；容器内 3000 端口建议映射到宿主 1630。", -1)),
                    (probeResult.value)
                      ? (_openBlock(), _createBlock(_component_v_alert, {
                          key: 0,
                          type: probeResult.value.code === 0 ? 'success' : 'error',
                          density: "compact",
                          variant: "tonal",
                          class: "mt-2"
                        }, {
                          default: _withCtx(() => [
                            _createTextVNode(_toDisplayString(probeResult.value.message), 1)
                          ]),
                          _: 1
                        }, 8, ["type"]))
                      : _createCommentVNode("", true),
                    _createVNode(_component_v_select, {
                      modelValue: form.media_server,
                      "onUpdate:modelValue": _cache[3] || (_cache[3] = $event => ((form.media_server) = $event)),
                      items: mediaServers.value,
                      multiple: "",
                      chips: "",
                      "closable-chips": "",
                      label: "同步到哪些媒体服务器",
                      placeholder: "请选择已启用的媒体服务器"
                    }, null, 8, ["modelValue", "items"]),
                    _cache[34] || (_cache[34] = _createElementVNode("p", { class: "ms-hint" }, "列表来自「设置 → 媒体服务器」里已启用的服务器，支持多选。", -1))
                  ]),
                  _createVNode(_component_v_divider),
                  _createElementVNode("section", _hoisted_12, [
                    _cache[37] || (_cache[37] = _createElementVNode("h3", { class: "ms-section__title" }, "一键自检", -1)),
                    _cache[38] || (_cache[38] = _createElementVNode("p", { class: "ms-hint" }, "逐项检查服务连通、媒体服务器、歌单格式与宿主音乐订阅能力；配错了会直接告诉你要改哪里。", -1)),
                    _createVNode(_component_v_btn, {
                      variant: "tonal",
                      "prepend-icon": "mdi-stethoscope",
                      loading: checking.value,
                      onClick: runCheck
                    }, {
                      default: _withCtx(() => [...(_cache[35] || (_cache[35] = [
                        _createTextVNode("开始自检", -1)
                      ]))]),
                      _: 1
                    }, 8, ["loading"]),
                    (checkResult.value)
                      ? (_openBlock(), _createElementBlock("div", _hoisted_13, [
                          (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(checkResult.value.checks, (c) => {
                            return (_openBlock(), _createElementBlock("div", {
                              key: c.key,
                              class: _normalizeClass(['ms-check__row', 'ms-check--' + c.state])
                            }, [
                              _cache[36] || (_cache[36] = _createElementVNode("span", { class: "ms-check__state" }, null, -1)),
                              _createElementVNode("span", _hoisted_14, _toDisplayString(c.title), 1),
                              _createElementVNode("span", _hoisted_15, [
                                _createTextVNode(_toDisplayString(c.message), 1),
                                (c.hint)
                                  ? (_openBlock(), _createElementBlock("span", _hoisted_16, " · " + _toDisplayString(c.hint), 1))
                                  : _createCommentVNode("", true)
                              ])
                            ], 2))
                          }), 128))
                        ]))
                      : _createCommentVNode("", true)
                  ])
                ], 64))
              : (tab.value === 'playlists')
                ? (_openBlock(), _createElementBlock(_Fragment, { key: 1 }, [
                    _createElementVNode("section", _hoisted_17, [
                      _cache[42] || (_cache[42] = _createElementVNode("h3", { class: "ms-section__title" }, "推荐歌单勾选", -1)),
                      _cache[43] || (_cache[43] = _createElementVNode("p", { class: "ms-hint" }, " 勾选 QQ 音乐 / 网易云的推荐歌单，一键加入下方歌单列表并立即同步；之后按定时周期自动同步。 QQ 匿名可取；网易云优先取匿名「推荐歌单」，失败时回退到需扫码登录的「每日推荐歌单」。只支持公开歌单。 ", -1)),
                      _createElementVNode("div", _hoisted_18, [
                        _createVNode(_component_v_select, {
                          modelValue: pickPlatform.value,
                          "onUpdate:modelValue": _cache[4] || (_cache[4] = $event => ((pickPlatform).value = $event)),
                          items: pickPlatforms,
                          label: "平台",
                          class: "ms-row__grow",
                          density: "compact"
                        }, null, 8, ["modelValue"]),
                        _createVNode(_component_v_text_field, {
                          modelValue: pickLimit.value,
                          "onUpdate:modelValue": _cache[5] || (_cache[5] = $event => ((pickLimit).value = $event)),
                          modelModifiers: { number: true },
                          type: "number",
                          min: "1",
                          max: "30",
                          step: "1",
                          label: "拉取数量",
                          class: "ms-row__grow",
                          density: "compact"
                        }, null, 8, ["modelValue"]),
                        _createVNode(_component_v_btn, {
                          variant: "tonal",
                          "prepend-icon": "mdi-refresh",
                          loading: pickLoading.value,
                          onClick: loadRecommendations
                        }, {
                          default: _withCtx(() => [...(_cache[39] || (_cache[39] = [
                            _createTextVNode("加载推荐歌单", -1)
                          ]))]),
                          _: 1
                        }, 8, ["loading"])
                      ]),
                      (pickHint.value)
                        ? (_openBlock(), _createBlock(_component_v_alert, {
                            key: 0,
                            type: "info",
                            density: "compact",
                            variant: "tonal",
                            class: "mt-2"
                          }, {
                            default: _withCtx(() => [
                              _createTextVNode(_toDisplayString(pickHint.value), 1)
                            ]),
                            _: 1
                          }))
                        : _createCommentVNode("", true),
                      (pickItems.value.length)
                        ? (_openBlock(), _createElementBlock("div", _hoisted_19, [
                            _createElementVNode("div", _hoisted_20, [
                              _createVNode(_component_v_btn, {
                                size: "x-small",
                                variant: "text",
                                onClick: toggleAllPicks
                              }, {
                                default: _withCtx(() => [
                                  _createTextVNode(_toDisplayString(allPicked.value ? '取消全选' : '全选'), 1)
                                ]),
                                _: 1
                              }),
                              _createElementVNode("span", _hoisted_21, "已选 " + _toDisplayString(selectedPicks.value.length) + " / " + _toDisplayString(pickItems.value.length), 1)
                            ]),
                            (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(pickItems.value, (item) => {
                              return (_openBlock(), _createElementBlock("div", {
                                key: item.platform + ':' + item.identifier,
                                class: "ms-pick__row"
                              }, [
                                _createVNode(_component_v_checkbox_btn, {
                                  modelValue: selectedPicks.value,
                                  "onUpdate:modelValue": _cache[6] || (_cache[6] = $event => ((selectedPicks).value = $event)),
                                  value: pickKey(item),
                                  density: "compact"
                                }, null, 8, ["modelValue", "value"]),
                                (item.cover)
                                  ? (_openBlock(), _createElementBlock("img", {
                                      key: 0,
                                      class: "ms-pick__cover",
                                      src: item.cover,
                                      alt: ""
                                    }, null, 8, _hoisted_22))
                                  : _createCommentVNode("", true),
                                _createElementVNode("div", _hoisted_23, [
                                  (item.source_url)
                                    ? (_openBlock(), _createElementBlock("a", {
                                        key: 0,
                                        class: "ms-pick__name",
                                        href: item.source_url,
                                        target: "_blank",
                                        rel: "noopener"
                                      }, _toDisplayString(item.name), 9, _hoisted_24))
                                    : (_openBlock(), _createElementBlock("span", _hoisted_25, _toDisplayString(item.name), 1)),
                                  _createElementVNode("span", _hoisted_26, [
                                    _createTextVNode(_toDisplayString(item.identifier), 1),
                                    (item.track_count)
                                      ? (_openBlock(), _createElementBlock("span", _hoisted_27, " · " + _toDisplayString(item.track_count) + " 首", 1))
                                      : _createCommentVNode("", true)
                                  ])
                                ])
                              ]))
                            }), 128)),
                            _createElementVNode("div", _hoisted_28, [
                              _createVNode(_component_v_btn, {
                                variant: "tonal",
                                "prepend-icon": "mdi-plus",
                                disabled: !selectedPicks.value.length,
                                loading: picking.value,
                                onClick: _cache[7] || (_cache[7] = $event => (addPicks(false)))
                              }, {
                                default: _withCtx(() => [...(_cache[40] || (_cache[40] = [
                                  _createTextVNode("加入歌单列表", -1)
                                ]))]),
                                _: 1
                              }, 8, ["disabled", "loading"]),
                              _createVNode(_component_v_btn, {
                                color: "primary",
                                variant: "flat",
                                "prepend-icon": "mdi-play-circle-outline",
                                disabled: !selectedPicks.value.length,
                                loading: picking.value,
                                onClick: _cache[8] || (_cache[8] = $event => (addPicks(true)))
                              }, {
                                default: _withCtx(() => [...(_cache[41] || (_cache[41] = [
                                  _createTextVNode("加入并立即同步", -1)
                                ]))]),
                                _: 1
                              }, 8, ["disabled", "loading"])
                            ]),
                            (pickResult.value)
                              ? (_openBlock(), _createElementBlock("p", _hoisted_29, _toDisplayString(pickResult.value), 1))
                              : _createCommentVNode("", true)
                          ]))
                        : (pickLoaded.value)
                          ? (_openBlock(), _createElementBlock("p", _hoisted_30, "没有加载到推荐歌单，换个平台或稍后重试。"))
                          : _createCommentVNode("", true)
                    ]),
                    _createVNode(_component_v_divider),
                    _createElementVNode("section", _hoisted_31, [
                      _cache[45] || (_cache[45] = _createElementVNode("h3", { class: "ms-section__title" }, "歌单列表", -1)),
                      _cache[46] || (_cache[46] = _createElementVNode("p", { class: "ms-hint" }, [
                        _createTextVNode(" 每行一条，"),
                        _createElementVNode("b", null, "直接粘贴歌单链接就能自动识别平台"),
                        _createTextVNode("（网易云 / QQ音乐 / Spotify）。 也可以写 "),
                        _createElementVNode("code", null, "歌单ID:播放列表名"),
                        _createTextVNode("（纯数字按网易云），或 "),
                        _createElementVNode("code", null, "qq:123456:名称"),
                        _createTextVNode(" 指定平台。 末尾可加 "),
                        _createElementVNode("code", null, ":张三,李四"),
                        _createTextVNode(" 做 Emby 多用户隔离；"),
                        _createElementVNode("code", null, "#"),
                        _createTextVNode(" 开头是注释。 ")
                      ], -1)),
                      _createVNode(_component_v_textarea, {
                        modelValue: form.playlists,
                        "onUpdate:modelValue": _cache[9] || (_cache[9] = $event => ((form.playlists) = $event)),
                        rows: "8",
                        "auto-grow": "",
                        label: "每行一个歌单",
                        placeholder: "https://music.163.com/playlist?id=2388086885:我喜欢的音乐\nqq:8888888888:QQ 精选"
                      }, null, 8, ["modelValue"]),
                      _createElementVNode("div", _hoisted_32, [
                        (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(parsedLines.value, (line) => {
                          return (_openBlock(), _createElementBlock("div", {
                            key: line.no,
                            class: _normalizeClass(['ms-line', line.ok ? '' : 'ms-line--err'])
                          }, [
                            _createElementVNode("span", _hoisted_33, "第 " + _toDisplayString(line.no) + " 行", 1),
                            _createElementVNode("span", _hoisted_34, _toDisplayString(line.ok ? (line.label + ' · ' + line.name) : line.error), 1),
                            (lineTests[line.no])
                              ? (_openBlock(), _createElementBlock("span", _hoisted_35, _toDisplayString(lineTests[line.no]), 1))
                              : _createCommentVNode("", true),
                            (line.ok)
                              ? (_openBlock(), _createBlock(_component_v_btn, {
                                  key: 1,
                                  size: "x-small",
                                  variant: "text",
                                  loading: !!testing[line.no],
                                  onClick: $event => (testLine(line))
                                }, {
                                  default: _withCtx(() => [...(_cache[44] || (_cache[44] = [
                                    _createTextVNode("测试读取", -1)
                                  ]))]),
                                  _: 1
                                }, 8, ["loading", "onClick"]))
                              : _createCommentVNode("", true)
                          ], 2))
                        }), 128)),
                        (!parsedLines.value.length)
                          ? (_openBlock(), _createElementBlock("p", _hoisted_36, "列表为空：先粘贴一条歌单再点「测试读取」。"))
                          : _createCommentVNode("", true)
                      ]),
                      _cache[47] || (_cache[47] = _createElementVNode("p", { class: "ms-hint" }, "「测试读取」会真的去平台取一次歌单，返回曲目数与前几首，保存前就能确认配置对不对。", -1))
                    ])
                  ], 64))
                : (_openBlock(), _createElementBlock(_Fragment, { key: 2 }, [
                    _createElementVNode("section", _hoisted_37, [
                      _cache[48] || (_cache[48] = _createElementVNode("h3", { class: "ms-section__title" }, "定时同步", -1)),
                      _createVNode(_component_v_text_field, {
                        modelValue: form.cron,
                        "onUpdate:modelValue": _cache[10] || (_cache[10] = $event => ((form.cron) = $event)),
                        placeholder: "0 4 * * *",
                        hint: "五位 cron 表达式，留空表示不定时，只能手动点「立即同步一次」",
                        label: "定时周期",
                        "persistent-hint": ""
                      }, null, 8, ["modelValue"])
                    ]),
                    _createVNode(_component_v_divider),
                    _createElementVNode("section", _hoisted_38, [
                      _cache[50] || (_cache[50] = _createElementVNode("h3", { class: "ms-section__title" }, "曲库匹配", -1)),
                      _createVNode(_component_v_switch, {
                        modelValue: form.exact_match,
                        "onUpdate:modelValue": _cache[11] || (_cache[11] = $event => ((form.exact_match) = $event)),
                        color: "primary",
                        inset: ""
                      }, {
                        label: _withCtx(() => [...(_cache[49] || (_cache[49] = [
                          _createElementVNode("span", { class: "ms-label" }, "曲目精确匹配", -1)
                        ]))]),
                        _: 1
                      }, 8, ["modelValue"]),
                      _cache[51] || (_cache[51] = _createElementVNode("p", { class: "ms-hint" }, "开启（默认）：歌名命中后「歌名 + 专辑名」或「歌名 + 歌手」任一命中即算匹配，专辑优先、同曲多版本取码率最高；关闭：只按歌名模糊匹配，更宽松但可能并入同名不同版本。", -1))
                    ]),
                    _createVNode(_component_v_divider),
                    _createElementVNode("section", _hoisted_39, [
                      _cache[52] || (_cache[52] = _createElementVNode("h3", { class: "ms-section__title" }, "缺失订阅", -1)),
                      _createVNode(_component_v_text_field, {
                        modelValue: form.subscribe_user,
                        "onUpdate:modelValue": _cache[12] || (_cache[12] = $event => ((form.subscribe_user) = $event)),
                        label: "订阅人",
                        placeholder: "歌单订阅",
                        hint: "写到宿主订阅记录的「用户」栏位，便于在订阅列表里区分来源",
                        "persistent-hint": ""
                      }, null, 8, ["modelValue"]),
                      _createVNode(_component_v_text_field, {
                        modelValue: form.subscribe_workers,
                        "onUpdate:modelValue": _cache[13] || (_cache[13] = $event => ((form.subscribe_workers) = $event)),
                        modelModifiers: { number: true },
                        type: "number",
                        min: "1",
                        max: "8",
                        step: "1",
                        label: "订阅并发数",
                        hint: "同时搜索 / 识别 / 订阅的条数（1-8）",
                        "persistent-hint": ""
                      }, null, 8, ["modelValue"]),
                      _cache[53] || (_cache[53] = _createElementVNode("p", { class: "ms-hint" }, "订阅走宿主官方音乐接口，插件不指定音乐来源；搜哪些库由「设置 → 音乐元数据源」决定，没启用会订阅失败。", -1))
                    ]),
                    _createVNode(_component_v_divider),
                    _createElementVNode("section", _hoisted_40, [
                      _cache[55] || (_cache[55] = _createElementVNode("h3", { class: "ms-section__title" }, "QQ 音乐推荐歌单", -1)),
                      _cache[56] || (_cache[56] = _createElementVNode("p", { class: "ms-hint" }, "开启后每轮自动读取 QQ 音乐「推荐歌单」，合并成一个固定播放列表「QQ推荐」并全量替换（旧曲目会被清掉，不会越堆越多）。匿名直连官方接口，不需要 QQ 登录，也不需要额外部署服务；只开这一项时 ncm-api 地址可留空。", -1)),
                      _createVNode(_component_v_switch, {
                        modelValue: form.qq_recommend_enabled,
                        "onUpdate:modelValue": _cache[14] || (_cache[14] = $event => ((form.qq_recommend_enabled) = $event)),
                        color: "primary",
                        inset: ""
                      }, {
                        label: _withCtx(() => [...(_cache[54] || (_cache[54] = [
                          _createElementVNode("span", { class: "ms-label" }, "同步 QQ 推荐歌单", -1)
                        ]))]),
                        _: 1
                      }, 8, ["modelValue"]),
                      _createElementVNode("div", _hoisted_41, [
                        _createVNode(_component_v_text_field, {
                          modelValue: form.qq_recommend_count,
                          "onUpdate:modelValue": _cache[15] || (_cache[15] = $event => ((form.qq_recommend_count) = $event)),
                          modelModifiers: { number: true },
                          type: "number",
                          min: "1",
                          max: "10",
                          step: "1",
                          disabled: !form.qq_recommend_enabled,
                          class: "ms-row__grow",
                          label: "每轮取几个推荐歌单",
                          hint: "1-10，默认 3",
                          "persistent-hint": ""
                        }, null, 8, ["modelValue", "disabled"]),
                        _createVNode(_component_v_text_field, {
                          modelValue: form.qq_recommend_track_limit,
                          "onUpdate:modelValue": _cache[16] || (_cache[16] = $event => ((form.qq_recommend_track_limit) = $event)),
                          modelModifiers: { number: true },
                          type: "number",
                          min: "1",
                          max: "500",
                          step: "10",
                          disabled: !form.qq_recommend_enabled,
                          class: "ms-row__grow",
                          label: "每个歌单最多取多少首",
                          hint: "1-500，默认 100",
                          "persistent-hint": ""
                        }, null, 8, ["modelValue", "disabled"])
                      ]),
                      _cache[57] || (_cache[57] = _createElementVNode("p", { class: "ms-hint" }, "推荐歌单常有几百首，QQ 接口限速 1 次 / 5 秒；数量与上限调得越大，一轮同步越久、缺歌清单也越多。", -1))
                    ]),
                    _createVNode(_component_v_divider),
                    _createElementVNode("section", _hoisted_42, [
                      _cache[62] || (_cache[62] = _createElementVNode("h3", { class: "ms-section__title" }, "网易云登录（仅每日推荐需要）", -1)),
                      _cache[63] || (_cache[63] = _createElementVNode("p", { class: "ms-hint" }, "同步公开歌单不需要登录。下面两个开关每天会新建播放列表，按需开启。", -1)),
                      _createElementVNode("div", _hoisted_43, [
                        _createElementVNode("span", {
                          class: _normalizeClass(['ms-chip', loggedIn.value ? 'ms-chip--ok' : 'ms-chip--muted'])
                        }, [
                          _createVNode(_component_v_icon, {
                            icon: loggedIn.value ? 'mdi-account-music' : 'mdi-account-off',
                            size: "14"
                          }, null, 8, ["icon"]),
                          _createTextVNode(" " + _toDisplayString(loggedIn.value ? `已登录：${username.value}` : '未登录'), 1)
                        ], 2),
                        _createVNode(_component_v_btn, {
                          size: "small",
                          variant: "tonal",
                          "prepend-icon": "mdi-qrcode",
                          loading: qrLoading.value,
                          onClick: getQrcode
                        }, {
                          default: _withCtx(() => [...(_cache[58] || (_cache[58] = [
                            _createTextVNode("扫码登录", -1)
                          ]))]),
                          _: 1
                        }, 8, ["loading"]),
                        _createVNode(_component_v_btn, {
                          size: "small",
                          variant: "tonal",
                          color: "error",
                          "prepend-icon": "mdi-logout",
                          disabled: !loggedIn.value,
                          onClick: logout
                        }, {
                          default: _withCtx(() => [...(_cache[59] || (_cache[59] = [
                            _createTextVNode("退出", -1)
                          ]))]),
                          _: 1
                        }, 8, ["disabled"])
                      ]),
                      (qrimg.value)
                        ? (_openBlock(), _createElementBlock("div", _hoisted_44, [
                            _createElementVNode("img", {
                              src: qrimg.value,
                              alt: "网易云扫码二维码"
                            }, null, 8, _hoisted_45),
                            _createElementVNode("div", _hoisted_46, _toDisplayString(qrMessage.value), 1)
                          ]))
                        : _createCommentVNode("", true),
                      _createVNode(_component_v_switch, {
                        modelValue: form.wy_daily_list,
                        "onUpdate:modelValue": _cache[17] || (_cache[17] = $event => ((form.wy_daily_list) = $event)),
                        color: "primary",
                        inset: ""
                      }, {
                        label: _withCtx(() => [...(_cache[60] || (_cache[60] = [
                          _createElementVNode("span", { class: "ms-label" }, "同步每日推荐歌单", -1)
                        ]))]),
                        _: 1
                      }, 8, ["modelValue"]),
                      _createVNode(_component_v_switch, {
                        modelValue: form.wy_daily_song,
                        "onUpdate:modelValue": _cache[18] || (_cache[18] = $event => ((form.wy_daily_song) = $event)),
                        color: "primary",
                        inset: ""
                      }, {
                        label: _withCtx(() => [...(_cache[61] || (_cache[61] = [
                          _createElementVNode("span", { class: "ms-label" }, "同步每日推荐歌曲", -1)
                        ]))]),
                        _: 1
                      }, 8, ["modelValue"])
                    ]),
                    _createVNode(_component_v_divider),
                    _createElementVNode("section", _hoisted_47, [
                      _cache[64] || (_cache[64] = _createElementVNode("h3", { class: "ms-section__title" }, "Spotify 凭据（仅 Spotify 歌单需要）", -1)),
                      _createElementVNode("div", _hoisted_48, [
                        _createVNode(_component_v_text_field, {
                          modelValue: form.spotify_client_id,
                          "onUpdate:modelValue": _cache[19] || (_cache[19] = $event => ((form.spotify_client_id) = $event)),
                          label: "Client ID",
                          class: "ms-row__grow"
                        }, null, 8, ["modelValue"]),
                        _createVNode(_component_v_text_field, {
                          modelValue: form.spotify_client_secret,
                          "onUpdate:modelValue": _cache[20] || (_cache[20] = $event => ((form.spotify_client_secret) = $event)),
                          label: "Client Secret",
                          class: "ms-row__grow",
                          type: "password"
                        }, null, 8, ["modelValue"])
                      ]),
                      _cache[65] || (_cache[65] = _createElementVNode("p", { class: "ms-hint" }, "在 developer.spotify.com/dashboard 创建 App 后取用；只支持公开歌单。", -1))
                    ])
                  ], 64))
          ], 64))
    ]),
    _createElementVNode("footer", _hoisted_49, [
      _createVNode(_component_v_btn, {
        variant: "tonal",
        "prepend-icon": "mdi-play-circle-outline",
        loading: running.value,
        onClick: runOnce
      }, {
        default: _withCtx(() => [...(_cache[66] || (_cache[66] = [
          _createTextVNode("立即同步一次", -1)
        ]))]),
        _: 1
      }, 8, ["loading"]),
      _createVNode(_component_v_spacer),
      _createVNode(_component_v_btn, {
        variant: "text",
        "prepend-icon": "mdi-format-list-bulleted",
        onClick: _cache[21] || (_cache[21] = $event => (emit('switch')))
      }, {
        default: _withCtx(() => [...(_cache[67] || (_cache[67] = [
          _createTextVNode("查看缺失清单", -1)
        ]))]),
        _: 1
      })
    ])
  ]))
}
}

};
const ConfigComponent = /*#__PURE__*/_export_sfc(_sfc_main, [['__scopeId',"data-v-6c6f561b"]]);

export { ConfigComponent as default };

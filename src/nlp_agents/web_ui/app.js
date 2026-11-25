(() => {
  'use strict';

  const API_ROOT = '/api';
  const STORAGE_KEY = 'teamwork.selectedSession';
  const AUTO_STEPS = 3;
  const DEFAULT_BUDGET = 64;
  const MIN_BUDGET = 4;
  const MAX_BUDGET = 512;
  const POLL_BUSY_MS = 1000;
  const POLL_IDLE_MS = 3000;
  const SESSION_REFRESH_MS = 20000;
  const FILE_LIMIT_NOTE = '文件较大，仅显示前 64 KiB。';

  const ICONS = {
    plus: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" aria-hidden="true"><path d="M12 5v14M5 12h14" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/></svg>',
    close: '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>',
    users: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" aria-hidden="true"><circle cx="9" cy="8.5" r="3" stroke="currentColor" stroke-width="1.6"/><path d="M3.8 19c.5-3 2.5-4.7 5.2-4.7s4.7 1.7 5.2 4.7" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/><path d="M15.5 6.4a2.6 2.6 0 0 1 0 5M16.8 14.6c2 .5 3.2 2 3.6 4.4" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>',
    lock: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" aria-hidden="true"><rect x="5" y="10" width="14" height="10" rx="2.5" stroke="currentColor" stroke-width="1.6"/><path d="M8.5 10V7.8a3.5 3.5 0 0 1 7 0V10" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>',
    alert: '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" aria-hidden="true"><path d="M12 8v5M12 16h.01M10.3 4.6 3.5 17a1.7 1.7 0 0 0 1.5 2.5h14a1.7 1.7 0 0 0 1.5-2.5L13.7 4.6a1.95 1.95 0 0 0-3.4 0Z" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    check: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" aria-hidden="true"><path d="m5 12.5 4.2 4.2L19 7" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    reject: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" aria-hidden="true"><path d="m7 7 10 10M17 7 7 17" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>',
    eye: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" aria-hidden="true"><path d="M2.8 12s3.2-6 9.2-6 9.2 6 9.2 6-3.2 6-9.2 6-9.2-6-9.2-6Z" stroke="currentColor" stroke-width="1.6"/><circle cx="12" cy="12" r="2.6" stroke="currentColor" stroke-width="1.6"/></svg>',
    download: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" aria-hidden="true"><path d="M12 4v10M8 10.5l4 4 4-4M5 19.5h14" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    file: '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" aria-hidden="true"><path d="M6.5 3.5h7l4 4v13h-11v-17Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/><path d="M13.5 3.8V8h3.8M9 12h6M9 15.5h4.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>',
    clock: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" aria-hidden="true"><circle cx="12" cy="12" r="8.2" stroke="currentColor" stroke-width="1.6"/><path d="M12 7.5v5l3 1.8" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    arrow: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" aria-hidden="true"><path d="m6 10 6 6 6-6" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    refresh: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" aria-hidden="true"><path d="M19 8.5A7.5 7.5 0 1 0 19.5 14M19 4v4.5h-4.5" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    info: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" aria-hidden="true"><circle cx="12" cy="12" r="8.5" stroke="currentColor" stroke-width="1.6"/><path d="M12 11v5M12 8h.01" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/></svg>'
  };

  const JOB_STATUS_LABELS = {
    idle: '空闲',
    queued: '等待中',
    running: '运行中',
    done: '已结束',
    error: '出错',
    paused: '已暂停',
    stopped: '已停止'
  };

  const ROLE_STATUS_LABELS = {
    idle: '空闲',
    ready: '就绪',
    available: '可用',
    reserved: '并行处理中',
    applied: '已返回',
    discarded: '已暂停处理',
    active: '进行中',
    working: '进行中',
    running: '进行中',
    busy: '进行中',
    done: '已完成',
    complete: '已完成',
    completed: '已完成',
    finished: '已完成',
    delivered: '已交付',
    waiting_human: '等待回复',
    budget_exhausted: '预算用尽',
    responded: '已回复',
    returned: '已返回',
    answered: '已回复',
    approved: '已批准',
    rejected: '已拒绝',
    validated: '已验证',
    revoked: '已撤销',
    published: '已发布',
    imported: '已导入',
    reopened: '已重新打开',
    yielded: '已让出',
    ok: '正常',
    error: '出错',
    failed: '失败',
    paused: '已暂停',
    stopped: '已停止',
    pending: '待处理',
    waiting: '等待中',
    queued: '等待中',
    blocked: '受阻'
  };

  const ROLE_ID_LABELS = {
    lead: '负责人',
    dev: '开发工程师',
    qa: '测试工程师',
    release: '发布工程师',
    chief_editor: '主编',
    reporter: '记者',
    fact_checker: '事实核查',
    editor: '编辑',
    fund_manager: '基金经理',
    research: '研究员',
    risk: '风控',
    marketing: '市场'
  };

  const PROFILE_PRESENTATION = {
    scenario_1_software_engineering: {
      label: '软件开发团队',
      description: '从需求拆分、开发实现到测试与发布，协作完成软件任务。'
    },
    scenario_2_newsroom: {
      label: '新闻编辑团队',
      description: '围绕选题、采访核查与编辑成稿，协作完成新闻报道。'
    },
    scenario_3_securities_fund: {
      label: '投资研究团队',
      description: '从研究分析、组合管理到风险与市场沟通，协作完成投资研究任务。'
    }
  };

  const ACTIVITY_TYPE_LABELS = {
    message: '消息',
    reply: '回复',
    run: '运行',
    step: '步骤',
    tool: '工具',
    tool_call: '工具调用',
    tool_observation: '工具调用',
    tool_error: '工具出错',
    delegation: '委派',
    wave_attempt: '并行协作',
    parent_continuation: '汇总后续',
    subtask_completed: '子任务完成',
    subtask_returned: '子任务返回',
    provider_error: '模型服务出错',
    budget_exhausted: '预算用尽',
    task_started: '任务开始',
    group_message: '群组消息',
    human_message: '私聊消息',
    human_request: '提问',
    approval_request: '审阅请求',
    finish_task: '任务交付',
    assistant_response: '模型回复',
    human_reply: '人工回复',
    tool_approval: '审阅决定',
    task_retry: '任务重试',
    session_revision: '任务修订',
    result: '结果',
    revision: '任务修订',
    question: '提问',
    approval: '审阅',
    review: '审阅',
    status: '状态变化',
    task: '任务'
  };

  const ACTIVITY_TYPE_WHITELIST = new Set([
    'delegation',
    'wave_attempt',
    'parent_continuation',
    'subtask_completed',
    'subtask_returned',
    'provider_error',
    'budget_exhausted',
    'tool_observation',
    'tool_error'
  ]);

  const PREVIEW_KEY_LABELS = {
    path: '路径',
    content: '内容',
    command: '命令',
    code: '代码',
    diff: '变更',
    patch: '变更',
    target: '目标',
    args: '参数',
    action: '操作',
    reason: '原因',
    tool: '工具',
    summary: '摘要',
    files: '文件',
    preview: '预览',
    title: '标题',
    url: '地址'
  };

  const state = {
    config: null,
    configLoaded: false,
    configLoading: false,
    sessions: [],
    sessionsLoading: true,
    sessionsError: false,
    sessionId: null,
    snapshot: null,
    snapshotLoading: false,
    loadError: '',
    channel: 'group',
    channelExplicit: false,
    sessionEpoch: 0,
    channelEpoch: 0,
    mutationEpoch: 0,
    writeDepth: 0,
    writeQueue: Promise.resolve(),
    pollTimer: null,
    pollInFlight: false,
    pollErrorText: '',
    sessionRefreshTimer: null,
    nearBottom: true,
    unread: 0,
    timelineInitialized: false,
    timelineSignature: '',
    timelineOrder: '',
    timelineKeys: new Set(),
    timelineCount: 0,
    messageCache: new Map(),
    drafts: new Map(),
    draftKeyRendered: '',
    composing: false,
    sendBusy: false,
    runBusy: false,
    stopBusy: false,
    replyBusy: false,
    budgetBusy: false,
    budgetDraft: '',
    budgetNotice: '',
    budgetSessionId: '',
    continueVisible: false,
    stopNotice: '',
    pendingDraft: '',
    pendingDraftRequest: '',
    pendingSignature: '',
    mobileRailOpen: false,
    inspectorOpen: false,
    errorMessage: '',
    emptyActionMode: 'new',
    newSessionOpen: false,
    newSessionBusy: false,
    newSessionLoading: false,
    newSessionProfiles: [],
    newSessionProviders: [],
    newSessionProfile: '',
    newSessionProvider: '',
    newSessionTrigger: null,
    fileEpoch: 0,
    fileTrigger: null,
    savedFocus: null
  };

  const els = {};

  const mqRailDrawer = window.matchMedia('(max-width: 780px)');
  const mqInspectorDrawer = window.matchMedia('(max-width: 1100px)');

  function cacheElements() {
    const names = [
      'appShell', 'workspace', 'drawerScrim', 'sessionRail', 'railCloseBtn', 'newSessionBtn',
      'sessionCount', 'sessionList', 'railToggle', 'workspaceTitle', 'topbarStatus',
      'workspaceSubtitle', 'topbarBudget', 'budgetUsed', 'budgetFill', 'providerChip',
      'newSessionTopBtn', 'inspectorToggle', 'errorBanner', 'errorText', 'errorDismiss',
      'configNotice', 'channelBar', 'conversationScroll', 'conversationLoading',
      'emptyState', 'emptyTitle', 'emptyText', 'emptyAction', 'thread', 'messageList',
      'activityHint', 'jumpLatest', 'jumpLatestCount', 'pendingRegion', 'composerArea',
      'continueBar', 'continueText', 'continueBtn', 'composerForm', 'composerChannel',
      'composerChannelText', 'composerHint', 'messageInput', 'sendState', 'stopBtn',
      'sendBtn', 'inspector', 'inspectorClose', 'inspectorBody', 'newSessionDialog',
      'newSessionClose', 'newSessionForm', 'newSessionLoading', 'newSessionFields',
      'profileCards', 'profileEmpty', 'memorySourceSelect', 'taskInput', 'providerCards', 'providerEmpty',
      'sessionTitle', 'budgetInput', 'budgetMinus', 'budgetPlus', 'budgetHelp',
      'newSessionNotice',
      'newSessionError', 'newSessionCostNote', 'newSessionCancel', 'createSessionBtn',
      'fileDialog', 'fileDialogTitle', 'fileMeta', 'fileDownload', 'fileClose',
      'fileLoading', 'fileError', 'fileTruncated', 'fileContent', 'liveRegion'
    ];
    for (const name of names) {
      els[name] = document.getElementById(name);
    }
  }

  function makeNode(tag, className, textValue) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (textValue !== undefined && textValue !== null) node.textContent = String(textValue);
    return node;
  }

  function makeIcon(name, extraClass) {
    const span = document.createElement('span');
    span.className = 'icon' + (extraClass ? ' ' + extraClass : '');
    span.setAttribute('aria-hidden', 'true');
    const template = document.createElement('template');
    template.innerHTML = ICONS[name] || '';
    if (template.content.firstElementChild) {
      span.appendChild(template.content.firstElementChild);
    }
    return span;
  }

  function appendAll(parent, children) {
    for (const child of children) {
      if (child !== null && child !== undefined) parent.appendChild(child);
    }
    return parent;
  }

  function safeArray(value) {
    return Array.isArray(value) ? value : [];
  }

  function asText(value) {
    if (value === null || value === undefined) return '';
    if (typeof value === 'string') return value;
    try {
      return JSON.stringify(value);
    } catch (_error) {
      return String(value);
    }
  }

  function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value));
  }

  function parseDate(value) {
    if (value === null || value === undefined || value === '') return null;
    let date;
    if (typeof value === 'number') {
      date = new Date(value < 1000000000000 ? value * 1000 : value);
    } else {
      date = new Date(value);
    }
    return Number.isNaN(date.getTime()) ? null : date;
  }

  function formatClock(value) {
    const date = parseDate(value);
    if (!date) return '';
    try {
      return new Intl.DateTimeFormat('zh-CN', {
        hour: '2-digit',
        minute: '2-digit',
        hour12: false
      }).format(date);
    } catch (_error) {
      return date.toTimeString().slice(0, 5);
    }
  }

  function formatDateTime(value) {
    const date = parseDate(value);
    if (!date) return '';
    try {
      return new Intl.DateTimeFormat('zh-CN', {
        year: 'numeric',
        month: 'long',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
        hour12: false
      }).format(date);
    } catch (_error) {
      return date.toLocaleString();
    }
  }

  function isSameDay(a, b) {
    return a.getFullYear() === b.getFullYear() &&
      a.getMonth() === b.getMonth() &&
      a.getDate() === b.getDate();
  }

  function formatRelative(value) {
    const date = parseDate(value);
    if (!date) return '';
    const now = new Date();
    const diff = now.getTime() - date.getTime();
    if (diff >= 0 && diff < 60000) return '刚刚';
    if (diff >= 0 && diff < 3600000) return `${Math.max(1, Math.floor(diff / 60000))} 分钟前`;
    if (isSameDay(date, now)) return `今天 ${formatClock(date)}`;
    const yesterday = new Date(now);
    yesterday.setDate(now.getDate() - 1);
    if (isSameDay(date, yesterday)) return `昨天 ${formatClock(date)}`;
    try {
      return new Intl.DateTimeFormat('zh-CN', { month: 'numeric', day: 'numeric' }).format(date);
    } catch (_error) {
      return `${date.getMonth() + 1}月${date.getDate()}日`;
    }
  }

  function formatBytes(value) {
    const bytes = Number(value);
    if (!Number.isFinite(bytes) || bytes < 0) return '—';
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(bytes < 10240 ? 1 : 0)} KiB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MiB`;
  }

  function statusLabel(raw) {
    if (!raw) return '—';
    const key = String(raw).toLowerCase();
    return ROLE_STATUS_LABELS[key] || String(raw);
  }

  function statusTone(raw) {
    const key = String(raw || '').toLowerCase();
    if (['running', 'working', 'busy', 'active'].includes(key)) return 'running';
    if (['done', 'complete', 'completed', 'finished', 'delivered', 'responded', 'returned', 'answered', 'approved'].includes(key)) return 'done';
    if (['error', 'failed', 'blocked', 'budget_exhausted', 'rejected'].includes(key)) return 'error';
    if (['paused', 'stopped'].includes(key)) return 'paused';
    if (['pending', 'waiting', 'waiting_human', 'queued'].includes(key)) return 'pending';
    return 'idle';
  }

  function jobStatusLabel(job) {
    if (!job) return '未开始';
    if (job.status === 'running' && job.pause_requested) return '正在停止';
    const key = String(job.status || '').toLowerCase();
    return JOB_STATUS_LABELS[key] || (job.status ? String(job.status) : '未开始');
  }

  function hasQueuedWork(snapshot) {
    if (!snapshot?.summary) return false;
    if (snapshot.summary.active_item) return true;
    const queueLength = Number(snapshot.summary.queue_length);
    return Number.isFinite(queueLength) && queueLength > 0;
  }

  function deriveSessionState(snapshot) {
    if (!snapshot) return null;
    if (snapshot.pending) {
      return {
        label: snapshot.pending.kind === 'approval' ? '待审阅' : '待回复',
        tone: 'pending'
      };
    }
    const waitingRole = safeArray(snapshot.roles)
      .find((role) => String(role?.status || '').toLowerCase() === 'waiting_human');
    if (waitingRole) return { label: '等待回复', tone: 'pending' };
    if (snapshot.busy || snapshot.job?.status === 'running') {
      return {
        label: snapshot.job?.pause_requested ? '正在停止' : '运行中',
        tone: 'running'
      };
    }
    const root = snapshot.summary?.tasks?.['1'] || null;
    const rootStatus = String(root?.status || '').toLowerCase();
    const rootDelivered = root?.delivered === true || rootStatus === 'delivered';
    const rootBudgetExhausted = rootStatus === 'budget_exhausted';
    const rootFailed = rootStatus === 'failed';
    if (rootBudgetExhausted || (budgetStats(snapshot).exhausted && !rootDelivered)) {
      return { label: '预算用尽', tone: 'error' };
    }
    if (snapshot.job?.status === 'error' && snapshot.job?.error?.code !== 'budget_exhausted') {
      return { label: '运行出错', tone: 'error' };
    }
    if (rootFailed) return { label: '执行失败', tone: 'error' };
    if (rootDelivered) return { label: '已交付', tone: 'done' };
    if (snapshot.job?.status === 'done') {
      if (hasQueuedWork(snapshot)) return { label: '等待继续', tone: 'pending' };
      return { label: '等待新消息', tone: 'idle' };
    }
    if (snapshot.job?.status === 'paused') return { label: '已暂停', tone: 'paused' };
    return { label: '就绪', tone: 'idle' };
  }

  function budgetStats(snapshot) {
    const budget = snapshot?.summary?.budget;
    const usedRaw = budget?.requests_used;
    const maxRaw = budget?.max_requests;
    const usedKnown = usedRaw !== null && usedRaw !== undefined && usedRaw !== '' &&
      Number.isFinite(Number(usedRaw)) && Number(usedRaw) >= 0;
    const maxKnown = maxRaw !== null && maxRaw !== undefined && maxRaw !== '' &&
      Number.isFinite(Number(maxRaw)) && Number(maxRaw) > 0;
    const used = usedKnown ? Number(usedRaw) : null;
    const max = maxKnown ? Number(maxRaw) : null;
    const remaining = usedKnown && maxKnown ? Math.max(0, max - used) : null;
    const exhausted = budget?.exhausted === true ||
      (usedKnown && maxKnown && used >= max);
    return {
      used,
      max,
      remaining,
      usedKnown,
      maxKnown,
      exhausted
    };
  }

  function setProgressMeter(element, value, max) {
    if (!element) return;
    if (Number.isFinite(max) && max > 0) {
      element.max = max;
    } else {
      element.removeAttribute('max');
    }
    if (Number.isFinite(value) && value >= 0 && Number.isFinite(max) && max > 0) {
      element.value = value;
    } else {
      element.removeAttribute('value');
    }
  }

  function budgetLimits() {
    const raw = state.config || {};
    const min = Number(raw.min_budget ?? raw.min_max_requests ?? raw.budget_limits?.min);
    const max = Number(raw.max_budget ?? raw.max_max_requests ?? raw.budget_limits?.max);
    const defaultValue = Number(
      raw.default_budget ?? raw.default_max_requests ?? raw.budget_limits?.default
    );
    return {
      min: Number.isFinite(min) && min > 0 ? Math.round(min) : MIN_BUDGET,
      max: Number.isFinite(max) && max > 0 ? Math.round(max) : MAX_BUDGET,
      default: Number.isFinite(defaultValue) && defaultValue > 0
        ? Math.round(defaultValue)
        : DEFAULT_BUDGET
    };
  }

  function profileById(id) {
    return safeArray(state.config?.profiles).find((profile) => profile.id === id) || null;
  }

  function providerById(id) {
    return safeArray(state.config?.providers).find((provider) => provider.id === id) || null;
  }

  function profileLabel(id) {
    const profile = profileById(id);
    if (profile?.label) return profile.label;
    const presentation = PROFILE_PRESENTATION[String(id || '')];
    if (presentation?.label) return presentation.label;
    return id ? String(id) : '团队会话';
  }

  function providerLabel(id) {
    const provider = providerById(id);
    return provider?.label || (id ? String(id) : '模型服务');
  }

  function providerModel(id) {
    const provider = providerById(id);
    if (provider?.model) return provider.model;
    return '';
  }

  function providerConfigured(id) {
    if (!state.config?.allow_live) return false;
    const provider = providerById(id);
    return provider?.configured === true;
  }

  function roleRecords() {
    return safeArray(state.snapshot?.roles);
  }

  function roleById(agentId) {
    return roleRecords().find((role) => role.agent_id === agentId) || null;
  }

  function roleDisplayLabel(agentId, fallbackRole) {
    if (agentId !== undefined && agentId !== null) {
      const key = String(agentId).toLowerCase();
      if (ROLE_ID_LABELS[key]) return ROLE_ID_LABELS[key];
    }
    if (fallbackRole) return String(fallbackRole);
    if (agentId !== undefined && agentId !== null) return String(agentId);
    return '角色';
  }

  function roleName(agentId) {
    const role = roleById(agentId);
    return roleDisplayLabel(agentId, role?.role);
  }

  function waitingHumanRoles(snapshot) {
    const source = snapshot || state.snapshot;
    return safeArray(source?.roles).filter(
      (role) => String(role?.status || '').toLowerCase() === 'waiting_human'
    );
  }

  function roleToneIndex(agentId) {
    const index = roleRecords().findIndex((role) => role.agent_id === agentId);
    return index >= 0 ? index : 0;
  }

  function channelRoleName(channel) {
    return channel === 'group' ? '群组' : roleName(channel);
  }

  function leadAgentIdForProfile(profileId) {
    const profile = profileById(profileId);
    const firstRole = safeArray(profile?.roles)[0];
    return firstRole?.agent_id !== undefined && firstRole?.agent_id !== null
      ? String(firstRole.agent_id)
      : '';
  }

  function channelExistsInRoles(channel, roles) {
    if (!channel) return false;
    const value = String(channel);
    if (value === 'group') return true;
    return safeArray(roles).some((role) => role && String(role.agent_id) === value);
  }

  function isChannelAvailable(channel) {
    return channelExistsInRoles(channel, state.snapshot?.roles);
  }

  function leaderChannelForProfile(profileId, roles) {
    const leadAgentId = leadAgentIdForProfile(profileId);
    if (!leadAgentId || !channelExistsInRoles(leadAgentId, roles)) return 'group';
    return leadAgentId;
  }

  function isLeadRole(agentId) {
    if (!agentId || agentId === 'group') return false;
    return leadAgentIdForProfile(state.snapshot?.profile) === String(agentId);
  }

  function privateChannelTitle(agentId) {
    const role = channelRoleName(agentId);
    return isLeadRole(agentId) ? '与负责人私聊' : `与 ${role} 私聊`;
  }

  function readDeepLink() {
    try {
      const params = new URLSearchParams(window.location.search || '');
      const session = params.get('session');
      const channel = params.get('channel');
      return {
        session: session ? String(session).trim() : '',
        channel: channel ? String(channel).trim() : ''
      };
    } catch (_error) {
      return { session: '', channel: '' };
    }
  }

  function syncLocationFromState() {
    if (!state.sessionId) return;
    try {
      const url = new URL(window.location.href);
      const sessionId = String(state.sessionId);
      const channel = state.channel ? String(state.channel) : 'group';
      if (url.searchParams.get('session') === sessionId && url.searchParams.get('channel') === channel) {
        return;
      }
      const params = new URLSearchParams();
      params.set('session', sessionId);
      params.set('channel', channel);
      url.search = params.toString();
      window.history.replaceState(window.history.state, '', url.toString());
    } catch (_error) {
      /* URL persistence is optional. */
    }
  }

  function isSelfSender(sender) {
    return ['user', 'owner', 'human', 'me', 'you', '__user__', 'local_user'].includes(String(sender || '').toLowerCase());
  }

  function messageSender(sender) {
    if (isSelfSender(sender)) return { name: '你', isSelf: true, role: null };
    if (String(sender || '').toLowerCase() === 'system') {
      return { name: '系统', isSelf: false, role: null };
    }
    const role = roleById(sender);
    if (role) return { name: roleName(sender), isSelf: false, role };
    return { name: sender ? String(sender) : '未知发送者', isSelf: false, role: null };
  }

  function currentDraftKey() {
    if (!state.sessionId) return '';
    return `${state.sessionId}|${state.channel}`;
  }

  function isBusySnapshot() {
    const snapshot = state.snapshot;
    return Boolean(snapshot && (snapshot.busy || snapshot.job?.status === 'running'));
  }

  function hasPending() {
    return Boolean(state.snapshot?.pending) || waitingHumanRoles(state.snapshot).length > 0;
  }

  function canCompose() {
    return Boolean(state.snapshot) &&
      !state.snapshotLoading &&
      !state.loadError &&
      state.writeDepth === 0 &&
      !isBusySnapshot() &&
      !hasPending() &&
      !budgetStats(state.snapshot).exhausted;
  }

  function canRunExplicitly() {
    const snapshot = state.snapshot;
    if (!snapshot || state.snapshotLoading || state.loadError) return false;
    if (!state.config?.allow_live) return false;
    if (!providerConfigured(snapshot.provider)) return false;
    if (snapshot.pending || waitingHumanRoles(snapshot).length > 0) return false;
    if (snapshot.busy || snapshot.job?.status === 'running') return false;
    if (budgetStats(snapshot).exhausted) return false;
    if (!hasQueuedWork(snapshot)) return false;
    return true;
  }

  function shouldAutoRun(snapshot) {
    if (!snapshot) return false;
    if (!state.config?.allow_live) return false;
    if (!providerConfigured(snapshot.provider)) return false;
    if (snapshot.pending || waitingHumanRoles(snapshot).length > 0) return false;
    if (snapshot.busy || snapshot.job?.status === 'running') return false;
    if (budgetStats(snapshot).exhausted) return false;
    if (!hasQueuedWork(snapshot)) return false;
    return true;
  }

  function readSelectedSession() {
    try {
      return window.localStorage.getItem(STORAGE_KEY);
    } catch (_error) {
      return null;
    }
  }

  function saveSelectedSession(id) {
    try {
      if (id) window.localStorage.setItem(STORAGE_KEY, id);
      else window.localStorage.removeItem(STORAGE_KEY);
    } catch (_error) {
      /* Selection persistence is optional. */
    }
  }

  class ApiError extends Error {
    constructor(message, code, status) {
      super(message);
      this.name = 'ApiError';
      this.code = code || '';
      this.status = status || 0;
    }
  }

  async function request(path, options) {
    const settings = options || {};
    const init = {
      method: settings.method || 'GET',
      headers: { Accept: 'application/json' },
      credentials: 'same-origin'
    };
    if (settings.body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(settings.body);
    }
    let response;
    try {
      response = await fetch(API_ROOT + path, init);
    } catch (_error) {
      throw new ApiError('无法连接到本地服务，请确认服务正在运行。', 'network_error', 0);
    }
    let data = null;
    try {
      data = await response.json();
    } catch (_error) {
      data = null;
    }
    if (!response.ok) {
      const message = data?.error?.message || defaultHttpMessage(response.status);
      throw new ApiError(message, data?.error?.code || '', response.status);
    }
    return data ?? {};
  }

  function defaultHttpMessage(status) {
    if (status === 400) return '请求内容不完整，请检查后重试。';
    if (status === 403) return '当前操作不被允许。';
    if (status === 404) return '没有找到对应的会话或文件。';
    if (status === 409) return '当前会话正在执行其他操作，请稍后再试。';
    if (status === 413) return '内容过大，请缩短后重试。';
    if (status >= 500) return '本地服务暂时不可用，请稍后重试。';
    return '操作没有完成，请稍后再试。';
  }

  function friendlyError(error) {
    if (!(error instanceof ApiError)) {
      return '操作没有完成，请稍后再试。';
    }
    if (error.status === 0) return error.message;
    if (error.status === 404) return '会话或文件不存在，可能已经被移除。';
    const code = String(error.code || '').toLowerCase();
    if (code === 'budget_not_increased') return '新预算必须高于当前上限。';
    if (code === 'retry_context_unavailable') return error.message || '未找到可安全恢复的失败上下文，请新建会话后继续。';
    if (error.status === 409) {
      if (/budget|预算/i.test(error.message)) return '请求预算已用尽，可在团队详情中显式提高预算。';
      return '当前会话正在执行其他操作，请稍后再试。';
    }
    if (code.includes('budget')) return '请求预算已用尽，可在团队详情中显式提高预算。';
    if (code.includes('pending') || code.includes('hitl')) return '还有待审阅事项，请先处理。';
    if (code.includes('live') || code.includes('allow')) return '模型未启用，当前无法运行。';
    if (code.includes('provider') || code.includes('credential')) return '所选模型服务尚未配置，当前无法运行。';
    if (error.message) return error.message;
    return '操作没有完成，请稍后再试。';
  }

  function showError(message) {
    const clean = String(message || '操作没有完成，请稍后再试。');
    state.errorMessage = clean;
    if (els.errorText) els.errorText.textContent = clean;
    if (els.errorBanner) els.errorBanner.hidden = false;
  }

  function clearError() {
    state.errorMessage = '';
    state.pollErrorText = '';
    if (els.errorBanner) els.errorBanner.hidden = true;
    if (els.errorText) els.errorText.textContent = '';
  }

  function announce(message) {
    if (!els.liveRegion) return;
    els.liveRegion.textContent = '';
    window.setTimeout(() => {
      els.liveRegion.textContent = String(message || '');
    }, 30);
  }

  function normalizeConfig(raw) {
    const profiles = safeArray(raw?.profiles)
      .filter((profile) => profile && profile.id !== undefined && profile.id !== null)
      .map((profile) => {
        const id = String(profile.id);
        const presentation = PROFILE_PRESENTATION[id] || null;
        return {
          id,
          label: presentation?.label || (profile.label ? String(profile.label) : id),
          description: presentation?.description || (profile.description ? String(profile.description) : ''),
          roles: safeArray(profile.roles)
            .filter((role) => role && role.agent_id !== undefined && role.agent_id !== null)
            .map((role) => ({
              agent_id: String(role.agent_id),
              role: role.role ? String(role.role) : String(role.agent_id)
            }))
        };
      });
    const providers = safeArray(raw?.providers)
      .filter((provider) => provider && provider.id !== undefined && provider.id !== null)
      .map((provider) => ({
        id: String(provider.id),
        label: provider.label ? String(provider.label) : String(provider.id),
        model: provider.model ? String(provider.model) : '',
        configured: provider.configured === true
      }));
    const batchSteps = Number(raw?.max_batch_steps);
    const minBudget = Number(raw?.min_budget ?? raw?.min_max_requests ?? raw?.budget_limits?.min);
    const maxBudget = Number(raw?.max_budget ?? raw?.max_max_requests ?? raw?.budget_limits?.max);
    const defaultBudget = Number(
      raw?.default_budget ?? raw?.default_max_requests ?? raw?.budget_limits?.default
    );
    const maxAutoParallel = Number(raw?.max_auto_parallel);
    return {
      allow_live: raw?.allow_live === true,
      providers,
      profiles,
      max_batch_steps: Number.isFinite(batchSteps) && batchSteps > 0 ? batchSteps : AUTO_STEPS,
      min_budget: Number.isFinite(minBudget) && minBudget > 0 ? Math.round(minBudget) : MIN_BUDGET,
      max_budget: Number.isFinite(maxBudget) && maxBudget > 0 ? Math.round(maxBudget) : MAX_BUDGET,
      default_budget: Number.isFinite(defaultBudget) && defaultBudget > 0
        ? Math.round(defaultBudget)
        : DEFAULT_BUDGET,
      max_auto_parallel: Number.isFinite(maxAutoParallel) && maxAutoParallel > 0
        ? Math.round(maxAutoParallel)
        : AUTO_STEPS
    };
  }

  async function loadConfig(options) {
    const opts = options || {};
    if (state.config && !opts.force) return state.config;
    state.configLoading = true;
    try {
      const raw = await request('/config');
      state.config = normalizeConfig(raw);
      state.configLoaded = true;
      return state.config;
    } catch (error) {
      if (!opts.quiet) showError(friendlyError(error));
      return null;
    } finally {
      state.configLoading = false;
    }
  }

  async function loadSessions(options) {
    const opts = options || {};
    const silent = opts.silent === true;
    if (!silent) {
      state.sessionsLoading = true;
      state.sessionsError = false;
      renderSessions();
    }
    try {
      const data = await request('/sessions');
      state.sessions = safeArray(data?.sessions).filter((session) => session && session.id);
      state.sessionsError = false;
    } catch (error) {
      state.sessionsError = true;
      if (!silent) showError(friendlyError(error));
    } finally {
      state.sessionsLoading = false;
      renderSessions();
      if (state.newSessionOpen) renderMemorySourceOptions();
      scheduleSessionRefresh();
    }
  }

  function scheduleSessionRefresh() {
    if (state.sessionRefreshTimer) window.clearTimeout(state.sessionRefreshTimer);
    if (document.visibilityState === 'hidden') return;
    state.sessionRefreshTimer = window.setTimeout(() => {
      state.sessionRefreshTimer = null;
      loadSessions({ silent: true });
    }, SESSION_REFRESH_MS);
  }

  function schedulePoll(delay) {
    if (state.pollTimer) {
      window.clearTimeout(state.pollTimer);
      state.pollTimer = null;
    }
    if (!state.sessionId || document.visibilityState === 'hidden') return;
    const wait = delay === undefined
      ? (isBusySnapshot() ? POLL_BUSY_MS : POLL_IDLE_MS)
      : delay;
    state.pollTimer = window.setTimeout(() => {
      state.pollTimer = null;
      pollSnapshot();
    }, Math.max(0, wait));
  }

  async function pollSnapshot() {
    if (state.pollInFlight || !state.sessionId || document.visibilityState === 'hidden') {
      if (!state.pollInFlight) schedulePoll();
      return;
    }
    const sessionId = state.sessionId;
    const channel = state.channel;
    const sessionEpoch = state.sessionEpoch;
    const channelEpoch = state.channelEpoch;
    const mutationEpoch = state.mutationEpoch;
    state.pollInFlight = true;
    try {
      const snapshot = await request(
        `/sessions/${encodeURIComponent(sessionId)}?channel=${encodeURIComponent(channel)}`
      );
      const stillCurrent = state.sessionId === sessionId &&
        state.channel === channel &&
        state.sessionEpoch === sessionEpoch &&
        state.channelEpoch === channelEpoch &&
        state.mutationEpoch === mutationEpoch &&
        state.writeDepth === 0;
      if (stillCurrent) {
        state.snapshotLoading = false;
        state.loadError = '';
        if (state.pollErrorText && state.errorMessage === state.pollErrorText) {
          clearError();
        }
        applySnapshot(snapshot, { source: 'poll' });
      }
    } catch (error) {
      const stillCurrent = state.sessionId === sessionId &&
        state.channel === channel &&
        state.sessionEpoch === sessionEpoch &&
        state.channelEpoch === channelEpoch;
      if (stillCurrent) {
        const message = friendlyError(error);
        if (!state.pollErrorText) {
          state.pollErrorText = message;
          showError(message);
        }
      }
    } finally {
      state.pollInFlight = false;
      schedulePoll();
    }
  }

  function resetTimeline() {
    state.messageCache.clear();
    state.timelineInitialized = false;
    state.timelineSignature = '';
    state.timelineOrder = '';
    state.timelineKeys = new Set();
    state.timelineCount = 0;
    state.unread = 0;
    state.nearBottom = true;
    if (els.messageList) els.messageList.replaceChildren();
    if (els.thread) els.thread.hidden = true;
    if (els.jumpLatest) els.jumpLatest.hidden = true;
    if (els.activityHint) els.activityHint.hidden = true;
  }

  function saveCurrentDraft() {
    if (!els.messageInput) return;
    const key = currentDraftKey();
    if (key) state.drafts.set(key, els.messageInput.value);
  }

  function applyDraftForCurrentChannel() {
    const key = currentDraftKey();
    if (key === state.draftKeyRendered) return;
    state.draftKeyRendered = key;
    const draft = key ? (state.drafts.get(key) || '') : '';
    if (els.messageInput && els.messageInput.value !== draft) {
      els.messageInput.value = draft;
    }
  }

  function renderSessions() {
    if (!els.sessionList) return;
    if (els.sessionCount) {
      els.sessionCount.textContent = String(state.sessions.length);
    }
    if (state.sessionsLoading) {
      const fragment = document.createDocumentFragment();
      for (let index = 0; index < 3; index += 1) {
        const skeleton = makeNode('div', 'session-skeleton');
        skeleton.setAttribute('aria-hidden', 'true');
        skeleton.appendChild(makeNode('span'));
        skeleton.appendChild(makeNode('span'));
        fragment.appendChild(skeleton);
      }
      els.sessionList.replaceChildren(fragment);
      return;
    }
    if (!state.sessions.length) {
      const empty = makeNode('p', 'rail-empty');
      empty.textContent = state.sessionsError ? '会话列表暂时没有载入。' : '还没有会话。';
      els.sessionList.replaceChildren(empty);
      return;
    }
    const fragment = document.createDocumentFragment();
    for (const session of state.sessions) {
      const active = session.id === state.sessionId;
      const item = makeNode('div', 'session-item-wrap');
      item.setAttribute('role', 'listitem');
      const button = makeNode('button', 'session-item' + (active ? ' is-active' : ''));
      button.type = 'button';
      button.dataset.sessionId = String(session.id);
      button.setAttribute('aria-current', active ? 'true' : 'false');
      const busy = session.busy === true || session.status === 'running';
      const tone = busy ? 'running' : statusTone(session.status);

      const dot = makeNode('span', `session-state-dot tone-${tone}`);
      dot.setAttribute('aria-hidden', 'true');
      const body = makeNode('div', 'session-item-body');
      const title = makeNode('span', 'session-item-title');
      title.textContent = session.title ? String(session.title) : '未命名会话';
      const meta = makeNode('span', 'session-item-meta');
      const time = makeNode('span', 'session-item-time');
      time.textContent = formatRelative(session.updated_at || session.created_at);
      meta.appendChild(time);
      const maxRequests = Number(session.max_requests);
      if (Number.isFinite(maxRequests) && maxRequests > 0) {
        const count = makeNode('span', 'session-item-count');
        const used = Number.isFinite(Number(session.requests_used)) && Number(session.requests_used) >= 0
          ? Number(session.requests_used)
          : null;
        count.textContent = `${used === null ? '—' : used}/${maxRequests}`;
        meta.appendChild(count);
      }
      body.appendChild(title);
      body.appendChild(meta);
      button.appendChild(dot);
      button.appendChild(body);
      const profileText = profileLabel(session.profile);
      button.title = `${session.title || '未命名会话'} · ${profileText}`;
      button.setAttribute(
        'aria-label',
        `${session.title || '未命名会话'}，${profileText}，${busy ? '运行中' : statusLabel(session.status)}，${formatRelative(session.updated_at || session.created_at)}`
      );
      button.addEventListener('click', () => selectSession(session.id));
      item.appendChild(button);
      fragment.appendChild(item);
    }
    els.sessionList.replaceChildren(fragment);
  }

  function renderHeader() {
    const snapshot = state.snapshot;
    if (!snapshot) {
      if (els.workspaceTitle) els.workspaceTitle.textContent = '团队工作台';
      if (els.workspaceSubtitle) els.workspaceSubtitle.textContent = '选择团队并开始任务';
      if (els.topbarStatus) els.topbarStatus.hidden = true;
      if (els.providerChip) els.providerChip.hidden = true;
      if (els.topbarBudget) els.topbarBudget.hidden = true;
      document.title = '团队工作台 · NLP Studio';
      return;
    }

    const title = snapshot.title ? String(snapshot.title) : '未命名会话';
    if (els.workspaceTitle) els.workspaceTitle.textContent = title;
    if (els.workspaceSubtitle) {
      const pieces = [profileLabel(snapshot.profile)];
      if (snapshot.provider) {
        const model = snapshot.model || providerModel(snapshot.provider);
        if (model) pieces.push(model);
      }
      els.workspaceSubtitle.textContent = pieces.filter(Boolean).join(' · ');
    }
    document.title = `${title} · 团队工作台`;

    const sessionState = state.loadError
      ? { label: '载入失败', tone: 'error' }
      : deriveSessionState(snapshot);
    if (els.topbarStatus) {
      if (!sessionState) {
        els.topbarStatus.hidden = true;
      } else {
        els.topbarStatus.hidden = false;
        els.topbarStatus.className = `status-pill tone-${sessionState.tone}`;
        els.topbarStatus.replaceChildren();
        const dot = makeNode('span', 'status-pill-dot');
        dot.setAttribute('aria-hidden', 'true');
        els.topbarStatus.appendChild(dot);
        els.topbarStatus.appendChild(document.createTextNode(sessionState.label));
      }
    }
    renderProviderChip();
    renderBudgetChip();
  }

  function renderProviderChip() {
    if (!els.providerChip) return;
    const snapshot = state.snapshot;
    if (!snapshot) {
      els.providerChip.hidden = true;
      els.providerChip.replaceChildren();
      return;
    }
    els.providerChip.hidden = false;
    els.providerChip.replaceChildren();
    els.providerChip.className = 'provider-chip';

    if (!state.config?.allow_live) {
      els.providerChip.classList.add('is-offline');
      els.providerChip.title = '当前未启用模型';
      els.providerChip.appendChild(makeIcon('alert'));
      els.providerChip.appendChild(makeNode('span', 'provider-name', '未启用模型'));
      return;
    }

    const label = providerLabel(snapshot.provider);
    const model = snapshot.model || providerModel(snapshot.provider);
    const configured = providerConfigured(snapshot.provider);
    if (!configured) els.providerChip.classList.add('is-unconfigured');
    const name = makeNode('span', 'provider-name', label);
    els.providerChip.appendChild(name);
    if (model) {
      els.providerChip.appendChild(makeNode('span', 'provider-model', model));
    }
    const stateText = configured ? '已配置' : '未配置';
    const badge = makeNode('span', `provider-badge ${configured ? 'is-ready' : 'is-missing'}`, stateText);
    els.providerChip.appendChild(badge);
    els.providerChip.title = `${label}${model ? ' · ' + model : ''} · ${stateText}`;
  }

  function renderBudgetChip() {
    if (!els.topbarBudget) return;
    const snapshot = state.snapshot;
    if (!snapshot) {
      els.topbarBudget.hidden = true;
      return;
    }
    const stats = budgetStats(snapshot);
    els.topbarBudget.hidden = false;
    els.topbarBudget.classList.toggle('is-exhausted', stats.exhausted);
    if (els.budgetUsed) {
      const usedText = stats.usedKnown ? String(stats.used) : '—';
      const maxText = stats.maxKnown ? String(stats.max) : '—';
      els.budgetUsed.textContent = `${usedText}/${maxText}`;
    }
    const ariaParts = [];
    ariaParts.push(stats.usedKnown ? `已用 ${stats.used} 次` : '已用次数暂未提供');
    if (stats.maxKnown) ariaParts.push(`共 ${stats.max} 次`);
    if (stats.remaining !== null) ariaParts.push(`剩余 ${stats.remaining} 次`);
    const budgetLabel = `请求预算：${ariaParts.join('，')}`;
    els.topbarBudget.setAttribute('aria-label', budgetLabel);
    if (els.budgetFill) {
      setProgressMeter(
        els.budgetFill,
        stats.usedKnown && stats.maxKnown ? stats.used : null,
        stats.maxKnown ? stats.max : null
      );
      els.budgetFill.setAttribute('aria-label', budgetLabel);
    }
  }

  function renderConfigNotice() {
    if (!els.configNotice) return;
    if (!state.config) {
      els.configNotice.hidden = true;
      return;
    }
    if (!state.config.allow_live) {
      els.configNotice.hidden = false;
      els.configNotice.className = 'config-notice is-warning';
      els.configNotice.textContent = state.snapshot
        ? '当前未启用模型。会话和消息可以保存，但不会自动运行。'
        : '当前未启用模型。可以创建并保存会话，但不会运行模型。';
      return;
    }
    if (state.snapshot && !providerConfigured(state.snapshot.provider)) {
      els.configNotice.hidden = false;
      els.configNotice.className = 'config-notice is-warning';
      els.configNotice.textContent = '所选模型服务尚未配置。会话和消息可以保存，但不会自动运行。';
      return;
    }
    els.configNotice.hidden = true;
    els.configNotice.replaceChildren();
  }

  function renderChannels() {
    if (!els.channelBar) return;
    const snapshot = state.snapshot;
    if (!snapshot) {
      els.channelBar.hidden = true;
      els.channelBar.replaceChildren();
      return;
    }
    els.channelBar.hidden = false;
    els.channelBar.replaceChildren();
    els.channelBar.setAttribute('role', 'tablist');
    els.channelBar.setAttribute('aria-label', '会话频道');

    const groupTab = makeChannelTab({
      channel: 'group',
      label: '群组',
      tone: 'idle',
      privateChannel: false,
      active: state.channel === 'group'
    });
    els.channelBar.appendChild(groupTab);

    safeArray(snapshot.roles).forEach((role, index) => {
      const roleLabel = roleDisplayLabel(role.agent_id, role.role);
      const tab = makeChannelTab({
        channel: String(role.agent_id),
        label: roleLabel,
        tone: statusTone(role.status),
        status: role.status,
        toneIndex: index,
        privateChannel: true,
        active: state.channel === role.agent_id
      });
      els.channelBar.appendChild(tab);
    });

    const activeTab = els.channelBar.querySelector('[aria-selected="true"]');
    if (els.conversationScroll) {
      els.conversationScroll.setAttribute('role', 'tabpanel');
      if (activeTab?.id) els.conversationScroll.setAttribute('aria-labelledby', activeTab.id);
      else els.conversationScroll.removeAttribute('aria-labelledby');
    }
  }

  function makeChannelTab(options) {
    const active = options.active;
    const tab = makeNode('button', 'channel-pill' + (active ? ' is-active' : ''));
    tab.type = 'button';
    tab.dataset.channel = options.channel;
    tab.id = options.channel === 'group'
      ? 'channel-tab-group'
      : `channel-tab-${String(options.channel).replace(/[^a-zA-Z0-9_-]/g, '-')}`;
    tab.setAttribute('role', 'tab');
    tab.setAttribute('aria-controls', 'conversationScroll');
    tab.setAttribute('aria-selected', active ? 'true' : 'false');
    tab.setAttribute('tabindex', active ? '0' : '-1');
    if (options.privateChannel) {
      const privateTitle = isLeadRole(options.channel)
        ? `与负责人 ${options.label} 私聊`
        : `与 ${options.label} 私聊`;
      tab.title = `${privateTitle} · 私密频道 · ${statusLabel(options.status)}`;
      tab.setAttribute(
        'aria-label',
        `${privateTitle}，私密频道，${statusLabel(options.status)}`
      );
      const avatar = makeNode('span', `channel-avatar avatar-tone-${options.toneIndex || 0}`);
      avatar.textContent = firstCharacter(options.label);
      avatar.setAttribute('aria-hidden', 'true');
      tab.appendChild(avatar);
      tab.appendChild(makeNode(
        'span',
        'channel-label',
        isLeadRole(options.channel) ? '与负责人私聊' : `与${options.label}私聊`
      ));
      tab.appendChild(makeIcon('lock', 'channel-lock'));
      const dot = makeNode('span', `channel-state-dot tone-${options.tone}`);
      dot.setAttribute('aria-hidden', 'true');
      tab.appendChild(dot);
    } else {
      tab.title = '群组公开频道';
      tab.setAttribute('aria-label', '群组，公开频道');
      tab.appendChild(makeIcon('users', 'channel-group-icon'));
      tab.appendChild(makeNode('span', 'channel-label', options.label));
    }
    tab.addEventListener('click', () => switchChannel(options.channel));
    return tab;
  }

  function firstCharacter(value) {
    const chars = Array.from(String(value || '').trim());
    return chars.length ? chars[0] : '·';
  }

  function renderComposer() {
    if (!els.composerArea) return;
    const snapshot = state.snapshot;
    if (!snapshot) {
      els.composerArea.hidden = true;
      if (els.continueBar) els.continueBar.hidden = true;
      return;
    }
    els.composerArea.hidden = false;
    applyDraftForCurrentChannel();

    if (els.composerChannel) {
      els.composerChannel.replaceChildren();
      els.composerChannel.className = 'composer-channel' + (state.channel === 'group' ? '' : ' is-private');
      els.composerChannel.appendChild(makeIcon(state.channel === 'group' ? 'users' : 'lock'));
      const label = state.channel === 'group'
        ? '群组频道 · 公开消息'
        : privateChannelTitle(state.channel);
      els.composerChannel.appendChild(makeNode('span', 'composer-channel-text', label));
    }

    if (els.composerHint) {
      els.composerHint.textContent = 'Enter 发送 · Shift+Enter 换行';
    }
    if (els.messageInput) {
      els.messageInput.placeholder = state.channel === 'group'
        ? '发送公开消息给群组…'
        : `给 ${channelRoleName(state.channel)} 发私聊消息…`;
    }
    updateComposerAvailability();
    renderContinueBar();
  }

  function updateComposerAvailability() {
    if (!els.messageInput || !els.sendBtn) return;
    const compose = canCompose();
    const snapshot = state.snapshot;
    els.messageInput.disabled = !compose;
    els.sendBtn.disabled = !compose || !els.messageInput.value.trim() || state.sendBusy;
    els.sendBtn.classList.toggle('is-loading', state.sendBusy);
    const sendLabel = els.sendBtn.querySelector('.send-label');
    if (sendLabel) sendLabel.textContent = state.sendBusy ? '发送中…' : '发送';
    els.composerForm?.classList.toggle('is-disabled', !compose);

    if (els.stopBtn) {
      const busy = isBusySnapshot();
      els.stopBtn.hidden = !busy;
      els.stopBtn.disabled = state.writeDepth > 0 || state.stopBusy;
      els.stopBtn.classList.toggle('is-loading', state.stopBusy);
      els.stopBtn.textContent = state.stopBusy || snapshot?.job?.pause_requested ? '正在停止…' : '停止';
    }

    if (els.sendState) {
      let text = '发送后将自动执行，直到完成、需要你回复/审批、停止或预算用尽';
      if (!snapshot) text = '';
      else if (state.loadError) text = '会话尚未载入，暂不可发送';
      else if (state.snapshotLoading) text = '正在载入会话…';
      else if (state.writeDepth > 0) text = '正在保存…';
      else if (hasPending()) {
        text = snapshot?.pending ? '请先处理待审阅事项' : '有角色在等待你的回复，请打开私聊处理';
      }
      else if (isBusySnapshot()) text = snapshot?.job?.pause_requested ? '正在停止，完成后可发送' : '自动执行中，完成后可发送';
      else if (budgetStats(snapshot).exhausted) text = '请求预算已用尽，可在团队详情中提高预算';
      else if (!state.config) text = '正在读取模型配置…';
      else if (!state.config.allow_live) text = '模型未启用，消息仅保存';
      else if (!providerConfigured(snapshot.provider)) text = '模型服务未配置，消息仅保存';
      els.sendState.textContent = text;
      els.sendState.hidden = !text;
    }

    const pendingButtons = document.querySelectorAll('[data-pending-action]');
    for (const button of pendingButtons) {
      button.disabled = state.writeDepth > 0 || state.replyBusy;
      button.classList.toggle('is-loading', state.replyBusy);
    }
    const pendingInput = document.getElementById('pendingReplyInput');
    if (pendingInput) pendingInput.readOnly = state.writeDepth > 0;
    if (els.continueBtn) {
      const canContinue = state.continueVisible && canRunExplicitly();
      els.continueBar.hidden = !canContinue;
      els.continueBtn.disabled = state.writeDepth > 0 || state.runBusy;
      els.continueBtn.classList.toggle('is-loading', state.runBusy);
      els.continueBtn.textContent = state.runBusy ? '正在继续…' : '继续执行';
      if (els.continueText && canContinue) {
        els.continueText.textContent = state.runBusy
          ? '正在开始自动执行…'
          : '自动执行尚未开始；可在这里重新启动。';
      }
    }
  }

  function renderContinueBar() {
    if (!els.continueBar) return;
    const show = state.continueVisible && canRunExplicitly();
    els.continueBar.hidden = !show;
  }

  function updateJumpButton() {
    if (!els.jumpLatest) return;
    const show = state.unread > 0;
    els.jumpLatest.hidden = !show;
    if (show && els.jumpLatestCount) {
      els.jumpLatestCount.textContent = String(state.unread);
    }
  }

  function isNearBottom() {
    const scroller = els.conversationScroll;
    if (!scroller) return true;
    return scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 84;
  }

  function toBottom(behavior) {
    const scroller = els.conversationScroll;
    if (!scroller) return;
    if (behavior === 'smooth') {
      try {
        scroller.scrollTo({ top: scroller.scrollHeight, behavior: 'smooth' });
      } catch (_error) {
        scroller.scrollTop = scroller.scrollHeight;
      }
    } else {
      scroller.scrollTop = scroller.scrollHeight;
    }
    state.nearBottom = true;
    state.unread = 0;
    updateJumpButton();
  }

  function isUsefulActivity(activity) {
    const type = String(activity?.type || '').toLowerCase();
    if (!ACTIVITY_TYPE_WHITELIST.has(type)) return false;
    if (type === 'tool_observation' || type === 'tool_error') {
      return /error|fail|timeout/i.test(String(activity?.status || ''));
    }
    return true;
  }

  function buildTimelineItems(snapshot) {
    const items = [];
    const channel = state.channel;
    const messageIds = new Set();
    const messages = safeArray(snapshot.messages);
    messages.forEach((message, index) => {
      if (!message) return;
      if (channel === 'group' && message.private === true) return;
      const content = asText(message.content);
      const recipients = safeArray(message.recipients).join(',');
      const id = message.id !== undefined && message.id !== null ? String(message.id) : `index-${index}`;
      messageIds.add(id);
      const next = messages[index + 1];
      // A text delivery can also be recorded as the next finish event.
      if (message.type === 'assistant_response' && next?.type === 'finish_task' &&
          message.sender === next.sender && content === asText(next.content)) return;
      items.push({
        kind: 'message',
        key: `m:${id}`,
        timestamp: parseDate(message.timestamp)?.getTime() || 0,
        sortIndex: index,
        signature: [id, message.sender, message.type, content, message.timestamp, message.private, recipients].join('\u0001'),
        data: message
      });
    });
    safeArray(snapshot.activity).forEach((activity, index) => {
      if (!activity) return;
      const id = activity.id !== undefined && activity.id !== null ? String(activity.id) : `index-${index}`;
      if (messageIds.has(id)) return;
      if (!isUsefulActivity(activity)) return;
      items.push({
        kind: 'activity',
        key: `a:${id}`,
        timestamp: parseDate(activity.timestamp)?.getTime() || 0,
        sortIndex: index,
        signature: [id, activity.agent_id, activity.type, activity.status, activity.timestamp].join('\u0001'),
        data: activity
      });
    });
    items.sort((a, b) => {
      if (a.timestamp !== b.timestamp) return a.timestamp - b.timestamp;
      if (a.kind !== b.kind) return a.kind === 'message' ? -1 : 1;
      return a.sortIndex - b.sortIndex;
    });
    return items;
  }

  function renderConversation(options) {
    const opts = options || {};
    if (!els.conversationScroll) return;
    if (state.snapshotLoading) {
      if (els.conversationLoading) els.conversationLoading.hidden = false;
      if (els.emptyState) els.emptyState.hidden = true;
      if (els.thread) els.thread.hidden = true;
      if (els.jumpLatest) els.jumpLatest.hidden = true;
      return;
    }
    if (els.conversationLoading) els.conversationLoading.hidden = true;
    if (state.loadError) {
      renderNoSnapshot();
      return;
    }
    if (!state.snapshot) {
      renderNoSnapshot();
      return;
    }
    const items = buildTimelineItems(state.snapshot);
    if (!items.length) {
      renderEmptyChannel();
      return;
    }
    if (els.emptyState) els.emptyState.hidden = true;
    renderTimeline(items, opts);
  }

  function renderNoSnapshot() {
    if (!els.emptyState) return;
    if (els.thread) els.thread.hidden = true;
    if (els.jumpLatest) els.jumpLatest.hidden = true;
    els.emptyState.hidden = false;
    els.emptyState.classList.remove('is-compact');

    if (state.sessionId && state.loadError) {
      els.emptyTitle.textContent = '这个会话暂时没有载入';
      els.emptyText.textContent = '请检查本地服务后再试一次，已保存的会话不会因此丢失。';
      setEmptyAction('retry', '重新载入');
      return;
    }
    if (state.sessionId) {
      els.emptyTitle.textContent = '正在准备会话';
      els.emptyText.textContent = '会话载入后会在这里显示消息与协作动态。';
      setEmptyAction('retry', '重新载入');
      return;
    }
    if (state.sessions.length > 0) {
      els.emptyTitle.textContent = '选择一个会话';
      els.emptyText.textContent = '从左侧打开已有会话，或者新建一个团队，把新的任务放进工作间。';
      setEmptyAction('new', '新建团队');
      return;
    }
    els.emptyTitle.textContent = '开始一个团队任务';
    els.emptyText.textContent = '选择一个团队模板，粘贴任务简报，团队就会开始协作。';
    setEmptyAction('new', '新建团队');
  }

  function setEmptyAction(mode, label) {
    state.emptyActionMode = mode;
    if (!els.emptyAction) return;
    els.emptyAction.hidden = false;
    els.emptyAction.textContent = label;
  }

  function renderEmptyChannel() {
    if (!els.emptyState) return;
    if (els.thread) els.thread.hidden = true;
    if (els.jumpLatest) els.jumpLatest.hidden = true;
    if (els.activityHint) els.activityHint.hidden = true;
    els.emptyState.hidden = false;
    els.emptyState.classList.add('is-compact');
    if (state.channel === 'group') {
      els.emptyTitle.textContent = '群组里还没有公开消息';
      els.emptyText.textContent = '从下方发送公开消息；角色的私密对话与产出文件不会显示在群组。切换到对应角色频道即可查看与负责人的私聊和私有产出。';
    } else {
      const role = channelRoleName(state.channel);
      els.emptyTitle.textContent = isLeadRole(state.channel)
        ? '和负责人的私聊还没有开始'
        : `和 ${role} 的私聊还没有开始`;
      els.emptyText.textContent = '下方输入的消息只会出现在这个私聊频道里。';
    }
    if (els.emptyAction) els.emptyAction.hidden = true;
    state.timelineInitialized = false;
    state.timelineSignature = '';
    state.timelineOrder = '';
    state.timelineKeys = new Set();
    state.messageCache.clear();
    if (els.messageList) els.messageList.replaceChildren();
    state.unread = 0;
    updateJumpButton();
  }

  function renderTimeline(items, opts) {
    const signature = items.map((item) => `${item.key}\u0002${item.signature}`).join('\u0001');
    const forceBottom = opts.forceBottom === true;
    const channelChanged = opts.channelChanged === true;
    if (!forceBottom && !channelChanged && signature === state.timelineSignature && !els.thread.hidden) {
      return;
    }

    const scroller = els.conversationScroll;
    const firstRender = !state.timelineInitialized || channelChanged;
    const nearBottom = forceBottom || firstRender || isNearBottom();
    const previousKeys = state.timelineKeys;
    let newCount = 0;
    if (!firstRender) {
      for (const item of items) {
        if (!previousKeys.has(item.key)) newCount += 1;
      }
    }

    const nodes = [];
    const desiredKeys = new Set(items.map((item) => item.key));
    for (const item of items) {
      let node = state.messageCache.get(item.key) || null;
      if (!node || node.dataset.signature !== item.signature) {
        const fresh = item.kind === 'message'
          ? renderMessageNode(item.data)
          : renderActivityNode(item.data);
        fresh.dataset.key = item.key;
        fresh.dataset.signature = item.signature;
        if (node && node.parentNode) node.replaceWith(fresh);
        node = fresh;
        state.messageCache.set(item.key, node);
      }
      nodes.push(node);
    }

    for (const key of Array.from(state.messageCache.keys())) {
      if (!desiredKeys.has(key)) state.messageCache.delete(key);
    }

    const desiredOrder = items.map((item) => item.key);
    const currentElements = Array.from(els.messageList.children);
    const currentOrder = currentElements.map((element) => element.dataset.key || '');
    const isPrefix = currentOrder.length <= desiredOrder.length &&
      currentOrder.every((key, index) => key === desiredOrder[index]);
    if (!isPrefix) {
      const fragment = document.createDocumentFragment();
      for (const node of nodes) fragment.appendChild(node);
      els.messageList.replaceChildren(fragment);
    } else {
      for (let index = currentOrder.length; index < nodes.length; index += 1) {
        els.messageList.appendChild(nodes[index]);
      }
    }

    els.thread.hidden = false;
    if (els.activityHint) {
      els.activityHint.hidden = !(state.channel === 'group' && safeArray(state.snapshot.roles).length > 0);
    }

    state.timelineInitialized = true;
    state.timelineSignature = signature;
    state.timelineOrder = desiredOrder.join('\u0001');
    state.timelineKeys = desiredKeys;
    state.timelineCount = items.length;

    if (els.jumpLatest) {
      if (nearBottom) {
        state.unread = 0;
      } else if (newCount > 0) {
        state.unread += newCount;
      }
      updateJumpButton();
    }

    window.requestAnimationFrame(() => {
      if (!scroller) return;
      if (forceBottom || firstRender || nearBottom) {
        toBottom();
      }
    });
  }

  function renderMessageNode(message) {
    const sender = messageSender(message.sender);
    const isSelf = sender.isSelf;
    const article = makeNode('article', 'message' + (isSelf ? ' is-self' : '') + (message.private ? ' is-private' : ''));
    article.setAttribute('role', 'listitem');

    if (isSelf) {
      const avatar = makeNode('span', 'message-avatar avatar-self', '你');
      avatar.setAttribute('aria-hidden', 'true');
      article.appendChild(avatar);
    } else if (sender.role) {
      const senderName = roleDisplayLabel(sender.role.agent_id, sender.role.role);
      article.appendChild(makeRoleAvatar(senderName, roleToneIndex(sender.role.agent_id), sender.role.status));
    } else {
      const avatar = makeNode('span', 'message-avatar avatar-neutral', firstCharacter(sender.name));
      avatar.setAttribute('aria-hidden', 'true');
      article.appendChild(avatar);
    }

    const body = makeNode('div', 'message-body');
    const head = makeNode('div', 'message-head');
    head.appendChild(makeNode('span', 'message-author', sender.name));
    const roleBadge = sender.role
      ? roleDisplayLabel(sender.role.agent_id, sender.role.role)
      : '';
    if (roleBadge && roleBadge !== sender.name) {
      head.appendChild(makeNode('span', 'message-role', roleBadge));
    }
    if (message.private === true) {
      const privateBadge = makeNode('span', 'message-private');
      privateBadge.appendChild(makeIcon('lock'));
      privateBadge.appendChild(document.createTextNode('私密'));
      head.appendChild(privateBadge);
    }
    const time = makeNode('time', 'message-time', formatClock(message.timestamp));
    if (message.timestamp) time.dateTime = String(message.timestamp);
    time.title = formatDateTime(message.timestamp);
    head.appendChild(time);
    body.appendChild(head);

    const content = makeNode('div', 'message-content');
    renderRichText(content, message.content);
    body.appendChild(content);

    article.appendChild(body);
    return article;
  }

  function makeRoleAvatar(name, toneIndex, status) {
    const wrapper = makeNode('span', 'message-avatar-wrap');
    const avatar = makeNode('span', `message-avatar avatar-tone-${toneIndex % 8}`, firstCharacter(name));
    avatar.setAttribute('aria-hidden', 'true');
    wrapper.appendChild(avatar);
    const tone = statusTone(status);
    const dot = makeNode('span', `avatar-status-dot tone-${tone}`);
    dot.setAttribute('aria-hidden', 'true');
    wrapper.appendChild(dot);
    return wrapper;
  }

  function renderActivityNode(activity) {
    const name = activity.agent_id ? roleName(activity.agent_id) : '团队';
    const toneIndex = activity.agent_id ? roleToneIndex(activity.agent_id) : 0;
    const row = makeNode('div', 'activity-row');
    row.setAttribute('role', 'listitem');
    const avatar = makeNode('span', `activity-avatar avatar-tone-${toneIndex % 8}`, firstCharacter(name));
    avatar.setAttribute('aria-hidden', 'true');
    row.appendChild(avatar);

    const text = makeNode('span', 'activity-text');
    text.appendChild(makeNode('strong', 'activity-agent', name));
    const typeKey = String(activity.type || '').toLowerCase();
    const typeLabel = typeKey === 'tool_error' ||
      (typeKey === 'tool_observation' && /error|fail|timeout/i.test(String(activity.status || '')))
      ? '工具出错'
      : (ACTIVITY_TYPE_LABELS[typeKey] || '协作动态');
    text.appendChild(document.createTextNode(` · ${typeLabel}`));
    row.appendChild(text);

    const status = makeNode('span', `activity-status tone-${statusTone(activity.status)}`, statusLabel(activity.status));
    row.appendChild(status);

    const time = makeNode('time', 'activity-time', formatClock(activity.timestamp));
    if (activity.timestamp) time.dateTime = String(activity.timestamp);
    time.title = formatDateTime(activity.timestamp);
    row.appendChild(time);
    return row;
  }

  function renderRichText(container, raw) {
    container.replaceChildren();
    const source = asText(raw);
    if (!source) return;
    const fencePattern = /```([^\n`]*)\r?\n?([\s\S]*?)```/g;
    let lastIndex = 0;
    let matched = false;
    let match;
    while ((match = fencePattern.exec(source)) !== null) {
      matched = true;
      if (match.index > lastIndex) {
        container.appendChild(makePlainText(source.slice(lastIndex, match.index)));
      }
      container.appendChild(makeCodeBlock(match[2], match[1]));
      lastIndex = fencePattern.lastIndex;
    }
    if (!matched) {
      container.appendChild(makePlainText(source));
      return;
    }
    if (lastIndex < source.length) {
      container.appendChild(makePlainText(source.slice(lastIndex)));
    }
  }

  function makePlainText(value) {
    const plain = makeNode('div', 'rich-plain');
    plain.textContent = value;
    return plain;
  }

  function makeCodeBlock(value, language) {
    const wrapper = makeNode('div', 'code-block');
    const lang = String(language || '').trim();
    if (lang) {
      const label = makeNode('span', 'code-language', lang.slice(0, 28));
      wrapper.appendChild(label);
    }
    const pre = document.createElement('pre');
    const code = document.createElement('code');
    code.textContent = value.replace(/\n$/, '');
    pre.appendChild(code);
    wrapper.appendChild(pre);
    return wrapper;
  }

  function renderPending() {
    if (!els.pendingRegion) return;
    const pending = state.snapshot?.pending || null;
    if (!pending) {
      const waiting = waitingHumanRoles();
      if (waiting.length > 0) {
        renderWaitingNotice(waiting);
        return;
      }
      els.pendingRegion.hidden = true;
      els.pendingRegion.replaceChildren();
      state.pendingSignature = '';
      state.pendingDraft = '';
      state.pendingDraftRequest = '';
      return;
    }

    const signature = [
      pending.request_id,
      pending.kind,
      pending.agent_id,
      pending.question,
      safeStringify(pending.preview)
    ].join('\u0001');
    const hasCard = Boolean(els.pendingRegion.querySelector('.pending-card'));
    if (signature === state.pendingSignature && hasCard) {
      updateComposerAvailability();
      return;
    }
    if (state.pendingDraftRequest !== String(pending.request_id || '')) {
      state.pendingDraft = '';
      state.pendingDraftRequest = String(pending.request_id || '');
    }

    state.pendingSignature = signature;
    els.pendingRegion.hidden = false;
    els.pendingRegion.replaceChildren();
    const card = makeNode('div', 'pending-card');

    const header = makeNode('div', 'pending-head');
    const headerMain = makeNode('div', 'pending-head-main');
    const mark = makeNode('span', 'pending-mark');
    mark.appendChild(makeIcon(pending.kind === 'approval' ? 'check' : 'alert'));
    headerMain.appendChild(mark);
    const titleWrap = makeNode('div', 'pending-title-wrap');
    titleWrap.appendChild(makeNode(
      'h2',
      'pending-title',
      pending.kind === 'approval' ? '需要你的决定' : '需要你的回复'
    ));
    const meta = makeNode('div', 'pending-meta');
    const agent = makeNode('span', 'pending-agent');
    agent.textContent = pending.agent_id ? roleName(pending.agent_id) : '团队角色';
    meta.appendChild(agent);
    meta.appendChild(makeNode(
      'span',
      'pending-kind',
      pending.kind === 'approval' ? '执行审阅' : '待回复问题'
    ));
    titleWrap.appendChild(meta);
    headerMain.appendChild(titleWrap);
    header.appendChild(headerMain);
    card.appendChild(header);

    const body = makeNode('div', 'pending-body');
    if (pending.question) {
      const question = makeNode('div', 'pending-question');
      renderRichText(question, pending.question);
      body.appendChild(question);
    }

    if (pending.kind === 'approval' && pending.preview) {
      body.appendChild(renderPreview(pending.preview));
    }

    const replyField = makeNode('div', 'pending-reply-field');
    const label = makeNode('label', 'field-label');
    label.htmlFor = 'pendingReplyInput';
    label.textContent = pending.kind === 'approval' ? '补充说明（可选）' : '你的回复';
    const textarea = makeNode('textarea', 'pending-reply-input');
    textarea.id = 'pendingReplyInput';
    textarea.rows = 2;
    textarea.maxLength = 4000;
    textarea.placeholder = pending.kind === 'approval'
      ? '可以补充批准或拒绝的理由…'
      : '写下你的回复…';
    textarea.value = state.pendingDraft || '';
    textarea.addEventListener('input', () => {
      state.pendingDraft = textarea.value;
      state.pendingDraftRequest = String(pending.request_id || '');
    });
    textarea.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' && (event.ctrlKey || event.metaKey) && !event.isComposing) {
        event.preventDefault();
        const primary = els.pendingRegion.querySelector('[data-pending-action="reply"], [data-pending-action="approve"]');
        if (primary && !primary.disabled) primary.click();
      }
    });
    replyField.appendChild(label);
    replyField.appendChild(textarea);
    body.appendChild(replyField);

    const inlineError = makeNode('p', 'pending-error');
    inlineError.hidden = true;
    body.appendChild(inlineError);

    const actions = makeNode('div', 'pending-actions');
    if (pending.kind === 'approval') {
      const reject = makeNode('button', 'btn danger small');
      reject.type = 'button';
      reject.dataset.pendingAction = 'reject';
      reject.appendChild(makeIcon('reject'));
      reject.appendChild(document.createTextNode('拒绝'));
      reject.addEventListener('click', () => submitPendingReply('reject', textarea, inlineError));
      const approve = makeNode('button', 'btn primary small');
      approve.type = 'button';
      approve.dataset.pendingAction = 'approve';
      approve.appendChild(makeIcon('check'));
      approve.appendChild(document.createTextNode('批准'));
      approve.addEventListener('click', () => submitPendingReply('approve', textarea, inlineError));
      actions.appendChild(reject);
      actions.appendChild(approve);
    } else {
      const reply = makeNode('button', 'btn primary small');
      reply.type = 'button';
      reply.dataset.pendingAction = 'reply';
      reply.textContent = '发送回复';
      reply.addEventListener('click', () => submitPendingReply(null, textarea, inlineError));
      actions.appendChild(reply);
    }
    body.appendChild(actions);
    card.appendChild(body);
    els.pendingRegion.appendChild(card);
    updateComposerAvailability();
  }

  function renderWaitingNotice(roles) {
    const signature = 'waiting\u0001' + roles
      .map((role) => `${role.agent_id}\u0001${role.status}`)
      .join('\u0002');
    const hasCard = Boolean(els.pendingRegion.querySelector('.pending-card'));
    if (signature === state.pendingSignature && hasCard) {
      updateComposerAvailability();
      return;
    }
    state.pendingSignature = signature;
    state.pendingDraft = '';
    state.pendingDraftRequest = '';
    els.pendingRegion.hidden = false;
    els.pendingRegion.replaceChildren();

    const card = makeNode('div', 'pending-card is-waiting-notice');
    const header = makeNode('div', 'pending-head');
    const headerMain = makeNode('div', 'pending-head-main');
    const mark = makeNode('span', 'pending-mark');
    mark.appendChild(makeIcon('alert'));
    headerMain.appendChild(mark);
    const titleWrap = makeNode('div', 'pending-title-wrap');
    titleWrap.appendChild(makeNode('h2', 'pending-title', '需要你的回复'));
    const meta = makeNode('div', 'pending-meta');
    meta.appendChild(makeNode('span', 'pending-agent', '私聊待处理'));
    meta.appendChild(makeNode('span', 'pending-kind', '问题'));
    titleWrap.appendChild(meta);
    headerMain.appendChild(titleWrap);
    header.appendChild(headerMain);
    card.appendChild(header);

    const body = makeNode('div', 'pending-body');
    body.appendChild(makeNode(
      'p',
      'pending-notice-text',
      '某角色需要你回复，打开私聊查看。'
    ));
    const list = makeNode('div', 'pending-notice-list');
    for (const role of roles) {
      const row = makeNode('div', 'pending-notice-row');
      const name = roleName(role.agent_id);
      row.appendChild(makeNode('span', 'pending-notice-role', name));
      const button = makeNode('button', 'btn primary small');
      button.type = 'button';
      button.textContent = '打开私聊';
      button.setAttribute('aria-label', `打开与 ${name} 的私聊，查看待回复问题`);
      button.addEventListener('click', () => {
        switchChannel(role.agent_id);
      });
      row.appendChild(button);
      list.appendChild(row);
    }
    body.appendChild(list);
    card.appendChild(body);
    els.pendingRegion.appendChild(card);
    updateComposerAvailability();
  }

  function renderPreview(preview) {
    const details = document.createElement('details');
    details.className = 'preview-block';
    details.open = true;
    const summary = document.createElement('summary');
    summary.className = 'preview-summary';
    summary.appendChild(makeIcon('eye'));
    summary.appendChild(document.createTextNode('执行预览'));
    details.appendChild(summary);

    const content = makeNode('div', 'preview-content');
    if (preview && typeof preview === 'object' && !Array.isArray(preview)) {
      const entries = Object.entries(preview);
      if (!entries.length) {
        content.appendChild(makeNode('p', 'preview-empty', '没有更多预览信息。'));
      }
      for (const [key, value] of entries) {
        content.appendChild(renderPreviewEntry(key, value));
      }
    } else {
      content.appendChild(renderPreviewValue(preview, 'preview'));
    }
    details.appendChild(content);
    return details;
  }

  function renderPreviewEntry(key, value) {
    const row = makeNode('div', 'preview-entry');
    row.appendChild(makeNode('div', 'preview-key', PREVIEW_KEY_LABELS[key] || key));
    row.appendChild(renderPreviewValue(value, key));
    return row;
  }

  function renderPreviewValue(value, key) {
    const wrapper = makeNode('div', 'preview-value');
    if (value === null || value === undefined) {
      wrapper.appendChild(makeNode('span', 'preview-none', '—'));
      return wrapper;
    }
    if (typeof value === 'string') {
      const keyName = String(key || '').toLowerCase();
      const codeLike = /content|code|command|diff|patch|source|script|text|body/.test(keyName) ||
        value.includes('\n');
      if (codeLike) {
        const pre = makeNode('pre', 'preview-code');
        const code = document.createElement('code');
        code.textContent = value;
        pre.appendChild(code);
        wrapper.appendChild(pre);
      } else {
        const plain = makeNode('p', 'preview-plain');
        plain.textContent = value;
        wrapper.appendChild(plain);
      }
      return wrapper;
    }
    if (typeof value === 'number' || typeof value === 'boolean') {
      wrapper.appendChild(makeNode('span', 'preview-plain', String(value)));
      return wrapper;
    }
    if (Array.isArray(value) || typeof value === 'object') {
      const pre = makeNode('pre', 'preview-code');
      const code = document.createElement('code');
      code.textContent = safeStringify(value, 2);
      pre.appendChild(code);
      wrapper.appendChild(pre);
      return wrapper;
    }
    wrapper.appendChild(makeNode('span', 'preview-plain', String(value)));
    return wrapper;
  }

  function safeStringify(value, spaces) {
    try {
      return JSON.stringify(value, null, spaces || 0);
    } catch (_error) {
      return String(value);
    }
  }

  async function submitPendingReply(decision, textarea, errorNode) {
    const pending = state.snapshot?.pending;
    if (!pending || state.writeDepth > 0 || state.replyBusy) return;
    const text = textarea.value;
    if (pending.kind !== 'approval' && !text.trim()) {
      showPendingError(errorNode, '请先写下你的回复。');
      textarea.focus();
      return;
    }
    if (decision && pending.kind !== 'approval') return;
    if (decision && !['approve', 'reject'].includes(decision)) return;

    const sessionId = state.sessionId;
    const sessionEpoch = state.sessionEpoch;
    const channelEpoch = state.channelEpoch;
    const requestId = String(pending.request_id || '');
    const payload = { request_id: pending.request_id, text };
    if (decision) payload.decision = decision;

    if (errorNode) errorNode.hidden = true;
    state.replyBusy = true;
    updateComposerAvailability();
    try {
      const snapshot = await queueWrite(() => request(
        `/sessions/${encodeURIComponent(sessionId)}/reply`,
        { method: 'POST', body: payload }
      ));
      state.pendingDraft = '';
      state.pendingDraftRequest = '';
      state.pendingSignature = '';
      state.continueVisible = false;
      let autoStarted = false;
      if (state.sessionId === sessionId && state.sessionEpoch === sessionEpoch) {
        if (state.channelEpoch === channelEpoch) {
          applySnapshot(snapshot, { source: 'reply' });
        } else {
          schedulePoll(0);
        }
        if (shouldAutoRun(snapshot)) {
          autoStarted = await runSession(sessionId, { auto: true, source: 'reply' });
        }
      }
      state.continueVisible = !autoStarted;
      announce(autoStarted
        ? '回复已发送，正在自动继续执行。'
        : '回复已发送。当前没有可自动继续的工作。');
      loadSessions({ silent: true });
    } catch (error) {
      state.pendingDraft = text;
      state.pendingDraftRequest = requestId;
      showPendingError(errorNode, friendlyError(error));
      showError(friendlyError(error));
      textarea.focus();
    } finally {
      state.replyBusy = false;
      updateComposerAvailability();
    }
  }

  function showPendingError(errorNode, message) {
    if (!errorNode) {
      showError(message);
      return;
    }
    errorNode.hidden = false;
    errorNode.textContent = message;
  }

  function renderInspector() {
    if (!els.inspectorBody) return;
    const snapshot = state.snapshot;
    if (!snapshot) {
      els.inspectorBody.replaceChildren();
      const placeholder = makeNode('div', 'inspector-placeholder');
      placeholder.appendChild(makeIcon('info', 'placeholder-icon'));
      placeholder.appendChild(makeNode(
        'p',
        '',
        '选择一个会话后，这里会显示团队角色、请求预算与产出文件。'
      ));
      els.inspectorBody.appendChild(placeholder);
      return;
    }
    els.inspectorBody.replaceChildren();
    els.inspectorBody.appendChild(renderOverviewCard(snapshot));
    els.inspectorBody.appendChild(renderJobCard(snapshot));
    els.inspectorBody.appendChild(renderRolesCard(snapshot));
    els.inspectorBody.appendChild(renderFilesCard(snapshot));
  }

  function inspectorCard(title, extraClass) {
    const section = makeNode('section', 'inspector-card' + (extraClass ? ' ' + extraClass : ''));
    const head = makeNode('div', 'inspector-card-head');
    head.appendChild(makeNode('h3', '', title));
    section.appendChild(head);
    return section;
  }

  function renderOverviewCard(snapshot) {
    const card = inspectorCard('会话概览');
    const stateInfo = deriveSessionState(snapshot);
    const stateRow = makeNode('div', 'overview-state');
    stateRow.appendChild(makeNode('span', `overview-state-dot tone-${stateInfo?.tone || 'idle'}`));
    stateRow.appendChild(makeNode('span', '', stateInfo?.label || '就绪'));
    card.appendChild(stateRow);

    const profile = profileById(snapshot.profile);
    const dl = makeNode('dl', 'meta-list');
    dl.appendChild(metaRow('团队', profile?.label || profileLabel(snapshot.profile)));
    dl.appendChild(metaRow('模型服务', providerLabel(snapshot.provider)));
    dl.appendChild(metaRow('模型', snapshot.model || providerModel(snapshot.provider) || '—'));
    card.appendChild(dl);

    const stats = budgetStats(snapshot);
    const budget = makeNode('div', 'budget-block');
    const budgetHead = makeNode('div', 'budget-head');
    budgetHead.appendChild(makeNode('span', 'budget-label', '请求预算'));
    const usedText = stats.usedKnown ? String(stats.used) : '—';
    const maxText = stats.maxKnown ? String(stats.max) : '—';
    budgetHead.appendChild(makeNode('strong', 'budget-count', `${usedText} / ${maxText}`));
    budget.appendChild(budgetHead);
    const meter = makeNode('progress', 'budget-meter' + (stats.exhausted ? ' is-exhausted' : ''));
    setProgressMeter(
      meter,
      stats.usedKnown && stats.maxKnown ? stats.used : null,
      stats.maxKnown ? stats.max : null
    );
    const ariaParts = [];
    ariaParts.push(stats.usedKnown ? `已用 ${stats.used} 次` : '已用次数暂未提供');
    if (stats.maxKnown) ariaParts.push(`共 ${stats.max} 次`);
    if (stats.remaining !== null) ariaParts.push(`剩余 ${stats.remaining} 次`);
    meter.setAttribute('aria-label', `请求预算：${ariaParts.join('，')}`);
    budget.appendChild(meter);
    let budgetHelp = '预算信息暂未提供。';
    if (stats.exhausted) {
      budgetHelp = '请求预算已用尽；可在下方显式提高预算，已用次数不会重置。';
    } else if (stats.usedKnown && stats.remaining !== null) {
      budgetHelp = `剩余 ${stats.remaining} 次请求。`;
    } else if (stats.usedKnown) {
      budgetHelp = `已用 ${stats.used} 次，预算上限暂未提供。`;
    } else if (stats.maxKnown && !stats.usedKnown) {
      budgetHelp = `预算上限 ${stats.max} 次，已用次数暂未提供。`;
    }
    budget.appendChild(makeNode('p', 'budget-help', budgetHelp));
    appendBudgetIncrease(budget, snapshot, stats);
    card.appendChild(budget);

    const policy = snapshot.execution_policy || null;
    if (policy) {
      const policyNote = policy.require_execution_approval
        ? '运行 Python 前需要你的审批。'
        : '日常 Python 在只读、离线沙盒中运行。关键操作和澄清问题会暂停等待。';
      card.appendChild(makeNode('p', 'inspector-note', policyNote));
    }

    if (!state.config?.allow_live) {
      card.appendChild(makeNode('p', 'inspector-note', '当前未启用模型，会话不会自动运行。'));
    } else if (!providerConfigured(snapshot.provider)) {
      card.appendChild(makeNode('p', 'inspector-note', '所选模型服务尚未配置，当前不会运行。'));
    }
    return card;
  }

  function appendBudgetIncrease(parent, snapshot, stats) {
    if (!stats.maxKnown) return;
    const limits = budgetLimits();
    const sessionId = String(snapshot.id || '');
    if (state.budgetSessionId !== sessionId) {
      state.budgetSessionId = sessionId;
      state.budgetDraft = String(stats.max);
      state.budgetNotice = '';
    }
    const wrapper = makeNode('div', 'budget-increase');
    const label = makeNode('label', 'field-label', '提高请求预算');
    label.htmlFor = 'budgetIncreaseInput';
    wrapper.appendChild(label);
    const row = makeNode('div', 'budget-increase-row');
    const input = document.createElement('input');
    input.type = 'number';
    input.className = 'budget-input';
    input.id = 'budgetIncreaseInput';
    input.min = String(Math.max(limits.min, stats.max + 1));
    input.max = String(limits.max);
    input.step = '1';
    input.inputMode = 'numeric';
    input.value = state.budgetDraft || String(stats.max);
    const button = makeNode('button', 'btn subtle small', state.budgetBusy ? '正在提高…' : '提高预算并继续');
    button.type = 'button';
    button.id = 'budgetIncreaseBtn';
    button.disabled = state.budgetBusy || !validBudgetTarget(input.value, stats, limits);
    input.addEventListener('input', () => {
      state.budgetDraft = input.value;
      button.disabled = state.budgetBusy || !validBudgetTarget(input.value, stats, limits);
    });
    button.addEventListener('click', () => increaseBudget(sessionId, input.value));
    row.appendChild(input);
    row.appendChild(button);
    wrapper.appendChild(row);
    if (stats.max >= limits.max) {
      wrapper.appendChild(makeNode('p', 'budget-help', `已达到本服务预算上限 ${limits.max} 次。`));
    } else {
      wrapper.appendChild(makeNode(
        'p',
        'budget-help',
        `可改为 ${stats.max + 1}–${limits.max} 次，保留已用次数。`
      ));
    }
    if (state.budgetNotice && state.budgetSessionId === sessionId) {
      wrapper.appendChild(makeNode('p', 'budget-notice', state.budgetNotice));
    }
    parent.appendChild(wrapper);
  }

  function validBudgetTarget(value, stats, limits) {
    const target = Number.parseInt(value, 10);
    if (!Number.isFinite(target)) return false;
    if (!stats.maxKnown) return false;
    return target > stats.max && target >= limits.min && target <= limits.max;
  }

  async function increaseBudget(sessionId, rawValue) {
    const snapshot = state.snapshot;
    if (!snapshot || String(snapshot.id) !== String(sessionId)) return;
    const stats = budgetStats(snapshot);
    const limits = budgetLimits();
    const target = Number.parseInt(rawValue, 10);
    if (!validBudgetTarget(rawValue, stats, limits)) {
      showError(`新预算必须大于当前 ${stats.max} 次且不超过 ${limits.max} 次。`);
      return;
    }
    if (state.budgetBusy) return;
    state.budgetBusy = true;
    state.budgetNotice = '';
    renderInspector();
    try {
      const response = await queueWrite(() => request(
        `/sessions/${encodeURIComponent(sessionId)}/budget`,
        { method: 'POST', body: { max_requests: target } }
      ));
      const notice = response?.budget_change?.message || response?.message || `预算上限已提高到 ${target} 次。`;
      state.budgetNotice = String(notice);
      state.budgetDraft = String(target);
      if (state.sessionId === sessionId) {
        if (state.channel === 'group') {
          applySnapshot(response, { source: 'budget' });
        } else {
          schedulePoll(0);
        }
        if (shouldAutoRun(response)) {
          await runSession(sessionId, { auto: true, source: 'budget' });
        }
      }
      announce(String(notice));
      loadSessions({ silent: true });
    } catch (error) {
      state.budgetNotice = '';
      showError(friendlyError(error));
      updateComposerAvailability();
    } finally {
      state.budgetBusy = false;
      renderInspector();
    }
  }

  function metaRow(term, value) {
    const row = makeNode('div', 'meta-row');
    row.appendChild(makeNode('dt', '', term));
    row.appendChild(makeNode('dd', '', value));
    return row;
  }

  function renderJobCard(snapshot) {
    const job = snapshot.job || {};
    const auto = job.auto === true || job.mode === 'auto';
    const card = inspectorCard(auto ? '自动运行' : '本批运行');
    const head = card.querySelector('.inspector-card-head');
    if (head) {
      head.appendChild(makeNode('span', `job-status tone-${statusTone(job.status)}`, jobStatusLabel(job)));
    }
    const stepsCompleted = Number.isFinite(Number(job.steps_completed)) ? Number(job.steps_completed) : 0;
    const maxSteps = Number.isFinite(Number(job.max_steps)) ? Number(job.max_steps) : 0;
    const detail = makeNode('div', 'job-steps');
    detail.appendChild(makeNode('span', '', auto ? '自动执行步骤' : '本批步骤'));
    detail.appendChild(makeNode('strong', '', maxSteps > 0 ? `${stepsCompleted} / ${maxSteps}` : `${stepsCompleted}`));
    card.appendChild(detail);

    const meter = makeNode('progress', 'job-meter');
    setProgressMeter(meter, maxSteps > 0 ? stepsCompleted : null, maxSteps > 0 ? maxSteps : null);
    meter.setAttribute(
      'aria-label',
      maxSteps > 0
        ? `${auto ? '自动执行' : '本批执行'}进度：已完成 ${stepsCompleted} 步，共 ${maxSteps} 步`
        : `${auto ? '自动执行' : '本批执行'}进度：已完成 ${stepsCompleted} 步`
    );
    card.appendChild(meter);

    if (job.status === 'running') {
      const parallel = Number.isFinite(Number(job.max_parallel)) ? Number(job.max_parallel) : 1;
      card.appendChild(makeNode(
        'p',
        'job-note',
        auto
          ? `正在自动执行：已完成 ${stepsCompleted} 步，本批最多 ${maxSteps} 步，并发上限 ${parallel}。将在完成、需要你回复/审批、停止或预算用尽时结束。`
          : `正在执行本批 ${stepsCompleted}/${maxSteps} 步，并发上限 ${parallel}。`
      ));
    }
    if (job.pause_requested) {
      card.appendChild(makeNode('p', 'job-note', '停止请求已收到，将在当前步骤结束后生效。'));
    }
    if (job.status === 'paused') {
      card.appendChild(makeNode('p', 'job-note', '任务已暂停。你可以发送新的消息或继续执行。'));
    }
    const root = snapshot.summary?.tasks?.['1'];
    const error = job.error || (root?.status === 'failed' ? root.error : null);
    if (job.status === 'error' || error) {
      const errorText = error?.code === 'provider_output_limit'
        ? '模型回复达到单次输出上限。已保存工作进度。'
        : (error?.message || '任务执行时出错。');
      card.appendChild(makeNode('p', 'job-error', errorText));
    }
    if (budgetStats(snapshot).exhausted) {
      card.appendChild(makeNode('p', 'job-note is-warning', '请求预算已用尽，可在上方显式提高预算后继续；累计用量不会重置。'));
    }
    if (state.stopNotice && snapshot.id === state.sessionId) {
      card.appendChild(makeNode('p', 'job-note', state.stopNotice));
    }
    return card;
  }

  function renderRolesCard(snapshot) {
    const card = inspectorCard('团队角色');
    const roles = safeArray(snapshot.roles);
    if (!roles.length) {
      card.appendChild(makeNode('p', 'inspector-empty', '暂无角色信息。'));
      return card;
    }
    const list = makeNode('div', 'role-list');
    roles.forEach((role, index) => {
      const roleLabel = roleDisplayLabel(role.agent_id, role.role);
      const row = makeNode('div', 'role-row');
      const avatar = makeNode('span', `role-avatar avatar-tone-${index % 8}`, firstCharacter(roleLabel));
      avatar.setAttribute('aria-hidden', 'true');
      row.appendChild(avatar);
      const info = makeNode('div', 'role-info');
      info.appendChild(makeNode('span', 'role-name', roleLabel));
      const meta = makeNode('div', 'role-meta');
      const dot = makeNode('span', `role-state-dot tone-${statusTone(role.status)}`);
      dot.setAttribute('aria-hidden', 'true');
      meta.appendChild(dot);
      meta.appendChild(makeNode('span', '', statusLabel(role.status)));
      if (Number.isFinite(Number(role.turns))) {
        meta.appendChild(makeNode('span', 'role-turns', `${Number(role.turns)} 轮`));
      }
      info.appendChild(meta);
      row.appendChild(info);
      if (state.channel !== role.agent_id) {
        const channelButton = makeNode('button', 'role-channel-btn');
        channelButton.type = 'button';
        channelButton.dataset.openChannel = String(role.agent_id);
        channelButton.textContent = '私聊';
        channelButton.setAttribute(
          'aria-label',
          isLeadRole(role.agent_id)
            ? `打开与负责人 ${roleLabel} 的私聊频道`
            : `打开与 ${roleLabel} 的私聊频道`
        );
        row.appendChild(channelButton);
      } else {
        row.classList.add('is-current');
        row.appendChild(makeNode('span', 'role-current', '当前'));
      }
      list.appendChild(row);
    });
    card.appendChild(list);
    return card;
  }

  function renderFilesCard(snapshot) {
    const card = inspectorCard('产出文件');
    const files = safeArray(snapshot.files);
    if (!files.length) {
      const empty = makeNode('div', 'files-empty');
      empty.appendChild(makeIcon('file'));
      if (state.channel === 'group') {
        empty.appendChild(makeNode('p', '', '群组不展示角色私有产出文件，切换到对应角色频道查看私聊与私有产出。'));
      } else {
        empty.appendChild(makeNode('p', '', '暂无产出文件'));
      }
      card.appendChild(empty);
      return card;
    }
    const list = makeNode('div', 'file-list');
    for (const file of files) {
      if (!file || file.path === undefined || file.path === null) continue;
      const agentId = file.agent_id !== undefined && file.agent_id !== null ? String(file.agent_id) : '';
      const path = String(file.path);
      const row = makeNode('div', 'file-row');
      const iconWrap = makeNode('span', 'file-icon');
      iconWrap.appendChild(makeIcon('file'));
      row.appendChild(iconWrap);
      const info = makeNode('div', 'file-info');
      const filename = path.split('/').pop() || path;
      info.appendChild(makeNode('span', 'file-name', filename));
      const meta = makeNode('div', 'file-meta-row');
      meta.appendChild(makeNode('span', '', agentId ? roleName(agentId) : '团队'));
      meta.appendChild(makeNode('span', '', formatBytes(file.size_bytes)));
      info.appendChild(meta);
      row.appendChild(info);
      const actions = makeNode('div', 'file-actions');
      const preview = makeNode('button', 'file-action');
      preview.type = 'button';
      preview.dataset.filePreview = 'true';
      preview.dataset.agentId = agentId;
      preview.dataset.filePath = path;
      preview.appendChild(makeIcon('eye'));
      preview.appendChild(document.createTextNode('预览'));
      preview.setAttribute('aria-label', `预览 ${filename}`);
      actions.appendChild(preview);

      const download = document.createElement('a');
      download.className = 'file-action';
      download.href = fileUrl(agentId, path, true);
      download.download = filename;
      download.appendChild(makeIcon('download'));
      download.appendChild(document.createTextNode('下载'));
      download.setAttribute('aria-label', `下载 ${filename}`);
      actions.appendChild(download);
      row.appendChild(actions);
      list.appendChild(row);
    }
    card.appendChild(list);
    return card;
  }

  function fileUrl(agentId, path, download) {
    if (!state.sessionId) return '#';
    const base = `${API_ROOT}/sessions/${encodeURIComponent(state.sessionId)}/file?agent_id=${encodeURIComponent(agentId)}&path=${encodeURIComponent(path)}`;
    return download ? `${base}&download=1` : base;
  }

  function renderAll(options) {
    renderSessions();
    renderHeader();
    renderConfigNotice();
    renderChannels();
    renderComposer();
    renderPending();
    renderInspector();
    renderConversation(options || {});
    updateComposerAvailability();
    updateJumpButton();
  }

  function applySnapshot(snapshot, options) {
    if (!snapshot || !snapshot.id) return;
    if (state.sessionId !== snapshot.id) return;
    const opts = options || {};
    const previousPendingId = state.snapshot?.pending?.request_id || '';
    const previousChannel = state.snapshot?.channel || '';
    const channelChanged = opts.channelChanged === true ||
      (previousChannel && snapshot.channel && previousChannel !== snapshot.channel);
    state.snapshot = snapshot;
    state.snapshotLoading = false;
    state.loadError = '';
    if (snapshot.channel === 'group' || snapshot.channel) {
      state.channel = snapshot.channel;
    }
    renderHeader();
    renderConfigNotice();
    renderChannels();
    renderComposer();
    renderPending();
    renderInspector();
    renderConversation({
      channelChanged,
      forceBottom: opts.forceBottom === true || channelChanged
    });
    updateComposerAvailability();
    const pendingId = snapshot.pending?.request_id || '';
    if (pendingId && pendingId !== previousPendingId) {
      announce(snapshot.pending?.kind === 'approval' ? '有新的执行审阅需要你处理。' : '有新的问题需要你回复。');
    }
    schedulePoll();
  }

  async function selectSession(sessionId, options) {
    const opts = options || {};
    if (!sessionId) return;
    const sessionKey = String(sessionId);
    const requestedChannel = opts.channel !== undefined && opts.channel !== null
      ? String(opts.channel)
      : '';
    if (state.sessionId === sessionKey && state.snapshot && !opts.force) {
      closeDrawers({ restoreFocus: true });
      if (requestedChannel && requestedChannel !== state.channel &&
          channelExistsInRoles(requestedChannel, state.snapshot.roles)) {
        await switchChannel(requestedChannel, { explicit: true });
      }
      return;
    }
    const preservedChannel = !requestedChannel && state.channelExplicit && state.channel
      ? String(state.channel)
      : '';
    const desiredChannel = requestedChannel || preservedChannel;
    closeDrawers({ restoreFocus: true });
    saveCurrentDraft();
    state.sessionId = sessionKey;
    saveSelectedSession(state.sessionId);
    state.sessionEpoch += 1;
    state.channelEpoch += 1;
    state.channel = 'group';
    state.channelExplicit = false;
    state.snapshot = null;
    state.snapshotLoading = true;
    state.loadError = '';
    state.continueVisible = false;
    state.budgetDraft = '';
    state.budgetNotice = '';
    state.budgetSessionId = '';
    state.stopNotice = '';
    state.pendingSignature = '';
    state.pendingDraft = '';
    state.pendingDraftRequest = '';
    state.draftKeyRendered = '';
    state.unread = 0;
    resetTimeline();
    clearError();
    renderAll({ forceBottom: true });
    await fetchSnapshotForCurrent({ forceBottom: true, channelChanged: true });
    if (!state.snapshot || state.loadError) return;
    if (desiredChannel && desiredChannel !== 'group' &&
        channelExistsInRoles(desiredChannel, state.snapshot.roles)) {
      await switchChannel(desiredChannel, { explicit: true });
      return;
    }
    if (desiredChannel === 'group') {
      state.channelExplicit = true;
      syncLocationFromState();
      return;
    }
    const leader = leaderChannelForProfile(state.snapshot.profile, state.snapshot.roles);
    if (leader !== 'group' && leader !== state.channel) {
      await switchChannel(leader, { explicit: false });
      return;
    }
    syncLocationFromState();
  }

  async function switchChannel(channel, options) {
    const opts = options || {};
    if (!state.snapshot) return;
    const channelId = String(channel);
    if (!channelExistsInRoles(channelId, state.snapshot.roles)) return;
    if (state.channel === channelId) {
      if (opts.explicit !== false) {
        state.channelExplicit = true;
        syncLocationFromState();
      }
      return;
    }
    saveCurrentDraft();
    state.channel = channelId;
    state.channelEpoch += 1;
    state.snapshotLoading = true;
    state.loadError = '';
    state.draftKeyRendered = '';
    resetTimeline();
    renderHeader();
    renderChannels();
    renderComposer();
    renderConversation();
    updateComposerAvailability();
    await fetchSnapshotForCurrent({ forceBottom: true, channelChanged: true });
    if (!state.loadError && state.snapshot?.channel === channelId) {
      state.channelExplicit = opts.explicit !== false;
      syncLocationFromState();
    }
  }

  async function fetchSnapshotForCurrent(options) {
    const opts = options || {};
    if (!state.sessionId) return;
    const sessionId = state.sessionId;
    const channel = state.channel;
    const sessionEpoch = state.sessionEpoch;
    const channelEpoch = state.channelEpoch;
    state.snapshotLoading = true;
    state.loadError = '';
    renderConversation();
    updateComposerAvailability();
    try {
      const snapshot = await request(
        `/sessions/${encodeURIComponent(sessionId)}?channel=${encodeURIComponent(channel)}`
      );
      if (state.sessionId !== sessionId ||
          state.channel !== channel ||
          state.sessionEpoch !== sessionEpoch ||
          state.channelEpoch !== channelEpoch) {
        return;
      }
      applySnapshot(snapshot, {
        channelChanged: opts.channelChanged === true,
        forceBottom: opts.forceBottom === true
      });
    } catch (error) {
      if (state.sessionId !== sessionId ||
          state.channel !== channel ||
          state.sessionEpoch !== sessionEpoch ||
          state.channelEpoch !== channelEpoch) {
        return;
      }
      state.snapshotLoading = false;
      const message = friendlyError(error);
      state.loadError = message;
      showError(message);
      renderHeader();
      renderComposer();
      renderConversation();
      updateComposerAvailability();
      if (error instanceof ApiError && error.status === 404 && opts.initial !== false) {
        handleMissingSession();
      }
    }
  }

  function handleMissingSession() {
    state.sessionId = null;
    state.snapshot = null;
    state.snapshotLoading = false;
    saveSelectedSession(null);
    resetTimeline();
    renderAll();
    loadSessions({ silent: true });
  }

  function queueWrite(task) {
    state.mutationEpoch += 1;
    state.writeDepth += 1;
    updateComposerAvailability();
    const run = state.writeQueue.then(task, task);
    state.writeQueue = run.catch(() => undefined);
    return run.finally(() => {
      state.writeDepth = Math.max(0, state.writeDepth - 1);
      updateComposerAvailability();
    });
  }

  async function submitMessage(event) {
    event.preventDefault();
    if (!state.snapshot || !canCompose() || state.sendBusy) return;
    const raw = els.messageInput.value;
    if (!raw.trim()) {
      els.messageInput.focus();
      return;
    }
    const sessionId = state.sessionId;
    const sessionEpoch = state.sessionEpoch;
    const channel = state.channel;
    const key = currentDraftKey();
    const recipient = channel === 'group' ? 'group' : channel;
    state.drafts.set(key, raw);
    state.sendBusy = true;
    updateComposerAvailability();
    try {
      const snapshot = await queueWrite(() => request(
        `/sessions/${encodeURIComponent(sessionId)}/message`,
        { method: 'POST', body: { recipient, text: raw } }
      ));
      state.drafts.delete(key);
      if (currentDraftKey() === key) {
        els.messageInput.value = '';
        state.draftKeyRendered = key;
      }
      const stillSameSession = state.sessionId === sessionId && state.sessionEpoch === sessionEpoch;
      if (stillSameSession) {
        if (state.channel === channel) {
          applySnapshot(snapshot, { source: 'message' });
        } else {
          schedulePoll(0);
        }
      }
      announce('消息已发送。');
      loadSessions({ silent: true });
      if (stillSameSession && shouldAutoRun(snapshot)) {
        const started = await runSession(sessionId, { auto: true, source: 'send' });
        if (!started) state.continueVisible = true;
      }
    } catch (error) {
      state.drafts.set(key, raw);
      if (currentDraftKey() === key && els.messageInput) {
        els.messageInput.value = raw;
      }
      showError(friendlyError(error));
      announce('消息发送失败。');
      if (currentDraftKey() === key) els.messageInput.focus();
    } finally {
      state.sendBusy = false;
      updateComposerAvailability();
      if (currentDraftKey() === key) els.messageInput.focus();
    }
  }

  async function runSession(sessionId, options) {
    const opts = typeof options === 'number'
      ? { steps: options, auto: false }
      : (options || {});
    const auto = opts.auto !== false;
    if (!sessionId || state.runBusy) return false;
    if (!state.config?.allow_live) {
      showError('模型未启用，当前无法运行。');
      return false;
    }
    if (state.sessionId === sessionId && state.snapshot && !providerConfigured(state.snapshot.provider)) {
      showError('所选模型服务尚未配置，当前无法运行。');
      return false;
    }
    const body = auto
      ? { auto: true }
      : { steps: clamp(Math.round(Number(opts.steps) || AUTO_STEPS), 1, AUTO_STEPS) };
    state.runBusy = true;
    updateComposerAvailability();
    try {
      const response = await queueWrite(() => request(
        `/sessions/${encodeURIComponent(sessionId)}/run`,
        { method: 'POST', body }
      ));
      if (state.sessionId === sessionId && state.snapshot) {
        const job = response?.job || state.snapshot.job;
        if (job) {
          state.snapshot.job = job;
          state.snapshot.busy = job.status === 'running';
        }
        state.continueVisible = false;
        state.stopNotice = '';
        renderHeader();
        renderComposer();
        renderInspector();
        updateComposerAvailability();
        schedulePoll(POLL_BUSY_MS);
      }
      announce(auto ? '已开始自动执行。' : '已开始执行。');
      loadSessions({ silent: true });
      return true;
    } catch (error) {
      showError(friendlyError(error));
      if (state.sessionId === sessionId) {
        state.continueVisible = true;
        updateComposerAvailability();
        schedulePoll(POLL_BUSY_MS);
      }
      return false;
    } finally {
      state.runBusy = false;
      updateComposerAvailability();
    }
  }

  async function stopSession() {
    if (!state.snapshot || state.stopBusy || state.writeDepth > 0) return;
    const sessionId = state.sessionId;
    state.stopBusy = true;
    state.stopNotice = '';
    updateComposerAvailability();
    try {
      const response = await queueWrite(() => request(
        `/sessions/${encodeURIComponent(sessionId)}/stop`,
        { method: 'POST', body: {} }
      ));
      if (state.sessionId === sessionId && state.snapshot) {
        if (response?.job) {
          state.snapshot.job = response.job;
          state.snapshot.busy = response.job.status === 'running' || response.job.status === 'queued';
        }
        state.stopNotice = response?.job?.pause_requested
          ? '停止请求已收到，将在当前步骤结束后生效。'
          : '已请求停止。';
        renderHeader();
        renderComposer();
        renderInspector();
        schedulePoll(POLL_BUSY_MS);
      }
      announce('已请求停止。');
    } catch (error) {
      showError(friendlyError(error));
    } finally {
      state.stopBusy = false;
      updateComposerAvailability();
    }
  }

  function openNewSession() {
    if (state.newSessionBusy) return;
    closeDrawers({ restoreFocus: true });
    state.newSessionTrigger = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    state.newSessionOpen = true;
    state.newSessionBusy = false;
    state.newSessionLoading = false;
    state.newSessionProfiles = [];
    state.newSessionProviders = [];
    state.newSessionProfile = '';
    state.newSessionProvider = '';
    state.pendingSignature = '';
    els.newSessionForm.reset();
    els.taskInput.value = '';
    els.sessionTitle.value = '';
    if (els.memorySourceSelect) els.memorySourceSelect.value = '';
    const limits = budgetLimits();
    if (els.budgetInput) {
      els.budgetInput.min = String(limits.min);
      els.budgetInput.max = String(limits.max);
      els.budgetInput.value = String(limits.default);
    }
    if (els.budgetHelp) {
      els.budgetHelp.textContent = `${limits.min}–${limits.max} 次，默认 ${limits.default} 次。用于限制本次会话的模型请求总量；会话内累计，刷新不会重置。`;
    }
    els.profileCards.replaceChildren();
    els.providerCards.replaceChildren();
    els.profileEmpty.hidden = true;
    els.providerEmpty.hidden = true;
    els.newSessionFields.hidden = true;
    els.newSessionLoading.hidden = false;
    els.newSessionLoading.replaceChildren();
    const spinner = makeNode('span', 'spinner');
    spinner.setAttribute('aria-hidden', 'true');
    els.newSessionLoading.appendChild(spinner);
    els.newSessionLoading.appendChild(makeNode('span', '', '正在读取团队配置…'));
    els.newSessionError.hidden = true;
    els.newSessionError.textContent = '';
    els.newSessionNotice.hidden = true;
    els.createSessionBtn.disabled = true;
    els.newSessionCancel.disabled = false;
    els.newSessionClose.disabled = false;
    document.body.classList.add('dialog-open');
    if (!els.newSessionDialog.open) els.newSessionDialog.showModal();
    loadNewSessionConfig();
  }

  async function loadNewSessionConfig() {
    state.newSessionLoading = true;
    state.newSessionProfiles = [];
    state.newSessionProviders = [];
    try {
      const raw = await request('/config');
      const config = normalizeConfig(raw);
      state.config = config;
      state.configLoaded = true;
      finishNewSessionConfig(config);
    } catch (error) {
      if (state.config) {
        finishNewSessionConfig(state.config);
        if (state.newSessionOpen) {
          showNewSessionError('无法刷新团队配置，正在使用上次读取的配置。');
        }
      } else {
        state.newSessionLoading = false;
        els.newSessionLoading.hidden = true;
        els.newSessionFields.hidden = true;
        els.createSessionBtn.disabled = true;
        showNewSessionError(friendlyError(error));
        showError(friendlyError(error));
      }
    }
  }

  function finishNewSessionConfig(config) {
    state.newSessionLoading = false;
    els.newSessionLoading.hidden = true;
    els.newSessionFields.hidden = false;
    state.newSessionProfiles = safeArray(config.profiles);
    state.newSessionProviders = safeArray(config.providers);
    state.newSessionProfile = config.profiles[0]?.id || '';
    const configured = config.providers.find((provider) => provider.configured === true);
    state.newSessionProvider = configured?.id || config.providers[0]?.id || '';
    renderProfileCards();
    renderProviderCards();
    renderMemorySourceOptions();
    updateNewSessionNotice();
    els.createSessionBtn.disabled = !(state.newSessionProfile && state.newSessionProvider) || state.newSessionBusy;
    window.setTimeout(() => {
      if (state.newSessionOpen && !els.newSessionFields.hidden) els.taskInput.focus();
    }, 30);
    renderHeader();
    renderConfigNotice();
  }

  function renderProfileCards() {
    els.profileCards.replaceChildren();
    const profiles = state.newSessionProfiles;
    els.profileEmpty.hidden = profiles.length > 0;
    if (!profiles.length) {
      els.profileEmpty.textContent = '暂无可用团队模板。';
      return;
    }
    profiles.forEach((profile, profileIndex) => {
      const label = makeNode('label', 'profile-card');
      const input = document.createElement('input');
      input.type = 'radio';
      input.name = 'team-profile';
      input.value = profile.id;
      input.className = 'visually-hidden-input';
      input.checked = profile.id === state.newSessionProfile;
      input.addEventListener('change', () => {
        state.newSessionProfile = profile.id;
        updateProfileSelection();
        renderMemorySourceOptions();
        updateNewSessionNotice();
      });
      label.appendChild(input);

      const inner = makeNode('div', 'profile-card-inner');
      const head = makeNode('div', 'profile-card-head');
      const mark = makeNode('span', `profile-mark avatar-tone-${profileIndex % 8}`);
      mark.appendChild(makeNode('span', '', firstCharacter(profile.label)));
      head.appendChild(mark);
      const titleWrap = makeNode('div', 'profile-title-wrap');
      titleWrap.appendChild(makeNode('span', 'profile-name', profile.label));
      titleWrap.appendChild(makeNode('span', 'profile-count', `${safeArray(profile.roles).length} 个角色`));
      head.appendChild(titleWrap);
      const check = makeNode('span', 'profile-check');
      check.appendChild(makeIcon('check'));
      head.appendChild(check);
      inner.appendChild(head);
      if (profile.description) {
        inner.appendChild(makeNode('p', 'profile-description', profile.description));
      }
      const roleList = makeNode('div', 'profile-roles');
      safeArray(profile.roles).forEach((role, roleIndex) => {
        const chip = makeNode('span', 'profile-role-chip');
        const dot = makeNode('span', `profile-role-dot avatar-tone-${roleIndex % 8}`);
        dot.setAttribute('aria-hidden', 'true');
        chip.appendChild(dot);
        chip.appendChild(makeNode('span', '', roleDisplayLabel(role.agent_id, role.role)));
        roleList.appendChild(chip);
      });
      if (!safeArray(profile.roles).length) {
        roleList.appendChild(makeNode('span', 'profile-role-empty', '角色信息暂未提供'));
      }
      inner.appendChild(roleList);
      label.appendChild(inner);
      els.profileCards.appendChild(label);
    });
    updateProfileSelection();
  }

  function updateProfileSelection() {
    for (const card of els.profileCards.querySelectorAll('.profile-card')) {
      const input = card.querySelector('input[type="radio"]');
      card.classList.toggle('is-selected', Boolean(input?.checked));
    }
  }

  function compatibleMemorySessions() {
    const profile = state.newSessionProfile;
    if (!profile) return [];
    return safeArray(state.sessions)
      .filter((session) => session && session.id && session.profile === profile)
      .sort((left, right) => String(right.updated_at || right.created_at || '')
        .localeCompare(String(left.updated_at || left.created_at || '')));
  }

  function renderMemorySourceOptions() {
    if (!els.memorySourceSelect) return;
    const previous = els.memorySourceSelect.value;
    const sessions = compatibleMemorySessions();
    const fragment = document.createDocumentFragment();
    const none = makeNode('option', '', '不复用记忆');
    none.value = '';
    fragment.appendChild(none);
    for (const session of sessions) {
      const option = makeNode(
        'option',
        '',
        `${session.title ? String(session.title) : '未命名会话'} · ${formatRelative(session.updated_at || session.created_at) || '已有会话'}`
      );
      option.value = String(session.id);
      fragment.appendChild(option);
    }
    els.memorySourceSelect.replaceChildren(fragment);
    els.memorySourceSelect.value = sessions.some((session) => String(session.id) === previous)
      ? previous
      : '';
    els.memorySourceSelect.disabled = sessions.length === 0;
  }

  function renderProviderCards() {
    els.providerCards.replaceChildren();
    const providers = state.newSessionProviders;
    els.providerEmpty.hidden = providers.length > 0;
    if (!providers.length) {
      els.providerEmpty.textContent = '暂无可用的模型服务。';
      return;
    }
    providers.forEach((provider) => {
      const label = makeNode('label', 'provider-card');
      const input = document.createElement('input');
      input.type = 'radio';
      input.name = 'model-provider';
      input.value = provider.id;
      input.className = 'visually-hidden-input';
      input.checked = provider.id === state.newSessionProvider;
      input.addEventListener('change', () => {
        state.newSessionProvider = provider.id;
        updateProviderSelection();
        updateNewSessionNotice();
      });
      label.appendChild(input);

      const inner = makeNode('div', 'provider-card-inner');
      const dot = makeNode('span', `provider-state-mark ${provider.configured ? 'is-configured' : 'is-unconfigured'}`);
      dot.setAttribute('aria-hidden', 'true');
      inner.appendChild(dot);
      const info = makeNode('div', 'provider-card-info');
      info.appendChild(makeNode('span', 'provider-card-name', provider.label));
      info.appendChild(makeNode('span', 'provider-card-model', provider.model || '模型未命名'));
      inner.appendChild(info);
      const badge = makeNode(
        'span',
        `provider-config-badge ${provider.configured ? 'is-ready' : 'is-missing'}`,
        provider.configured ? '已配置' : '未配置'
      );
      inner.appendChild(badge);
      label.appendChild(inner);
      els.providerCards.appendChild(label);
    });
    updateProviderSelection();
  }

  function updateProviderSelection() {
    for (const card of els.providerCards.querySelectorAll('.provider-card')) {
      const input = card.querySelector('input[type="radio"]');
      card.classList.toggle('is-selected', Boolean(input?.checked));
    }
  }

  function updateNewSessionNotice() {
    if (!state.newSessionOpen && !els.newSessionDialog.open) return;
    const provider = providerById(state.newSessionProvider);
    const live = state.config?.allow_live === true;
    const canRun = live && provider?.configured === true;
    let note = '';
    if (!live) {
      note = '当前未启用模型。开始任务只会创建会话并保存任务，不会运行模型。';
    } else if (provider && !provider.configured) {
      note = '所选模型服务尚未配置。开始任务只会创建会话，不会自动运行。';
    }
    if (note) {
      els.newSessionNotice.hidden = false;
      els.newSessionNotice.className = 'config-notice inline-notice is-warning';
      els.newSessionNotice.textContent = note;
    } else {
      els.newSessionNotice.hidden = true;
      els.newSessionNotice.textContent = '';
    }
    if (canRun) {
      els.newSessionCostNote.textContent = '开始任务会创建会话并自动执行，直到任务结束、需要你回复/审批、你点击停止或预算用尽，可能产生模型调用费用。';
    } else if (live) {
      els.newSessionCostNote.textContent = '所选模型服务未配置，开始任务只会创建并保存会话。';
    } else {
      els.newSessionCostNote.textContent = '当前未启用模型，开始任务只会创建并保存会话。';
    }
    els.createSessionBtn.disabled = state.newSessionBusy ||
      state.newSessionLoading ||
      !state.newSessionProfile ||
      !state.newSessionProvider ||
      !state.newSessionProfiles.length ||
      !state.newSessionProviders.length;
  }

  function normalizeBudgetValue() {
    const limits = budgetLimits();
    let value = Number.parseInt(els.budgetInput.value, 10);
    if (!Number.isFinite(value)) value = limits.default;
    value = clamp(value, limits.min, limits.max);
    els.budgetInput.value = String(value);
    return value;
  }

  function stepBudget(delta) {
    const limits = budgetLimits();
    let value = Number.parseInt(els.budgetInput.value, 10);
    if (!Number.isFinite(value)) value = limits.default;
    value = clamp(value + delta, limits.min, limits.max);
    els.budgetInput.value = String(value);
  }

  function showNewSessionError(message) {
    els.newSessionError.hidden = false;
    els.newSessionError.textContent = String(message);
  }

  async function createSessionFromForm(event) {
    event.preventDefault();
    if (state.newSessionBusy) return;
    els.newSessionError.hidden = true;
    const task = els.taskInput.value.trim();
    if (!task) {
      showNewSessionError('请先填写任务描述。');
      els.taskInput.focus();
      return;
    }
    if (!state.newSessionProfile) {
      showNewSessionError('请选择一个团队模板。');
      return;
    }
    if (!state.newSessionProvider) {
      showNewSessionError('请选择一个模型服务。');
      return;
    }
    const maxRequests = normalizeBudgetValue();
    const title = els.sessionTitle.value.trim();
    const body = {
      profile: state.newSessionProfile,
      provider: state.newSessionProvider,
      task,
      max_requests: maxRequests
    };
    if (title) body.title = title;
    const memorySource = els.memorySourceSelect?.value;
    if (memorySource) body.memory_source_session_id = memorySource;

    state.newSessionBusy = true;
    els.createSessionBtn.disabled = true;
    els.createSessionBtn.classList.add('is-loading');
    els.createSessionBtn.textContent = '正在创建…';
    els.newSessionCancel.disabled = true;
    els.newSessionClose.disabled = true;
    try {
      const snapshot = await queueWrite(() => request('/sessions', { method: 'POST', body }));
      state.newSessionBusy = false;
      els.createSessionBtn.classList.remove('is-loading');
      closeNewSession();
      await activateSession(snapshot);
      loadSessions({ silent: true });
      announce('会话已创建。');
      const activeSnapshot = state.snapshot;
      if (!state.loadError && shouldAutoRun(activeSnapshot)) {
        const started = await runSession(activeSnapshot.id, { auto: true, source: 'create' });
        if (!started) state.continueVisible = true;
      } else {
        announce(state.config?.allow_live
          ? '会话已创建。所选模型服务未配置，没有自动运行。'
          : '会话已创建。当前未启用模型，没有自动运行。');
      }
    } catch (error) {
      state.newSessionBusy = false;
      els.createSessionBtn.classList.remove('is-loading');
      els.createSessionBtn.textContent = '开始任务';
      els.newSessionCancel.disabled = false;
      els.newSessionClose.disabled = false;
      showNewSessionError(friendlyError(error));
      showError(friendlyError(error));
      updateNewSessionNotice();
    }
  }

  async function activateSession(snapshot) {
    if (!snapshot || !snapshot.id) return;
    state.sessionId = String(snapshot.id);
    saveSelectedSession(state.sessionId);
    state.sessionEpoch += 1;
    state.channelEpoch += 1;
    state.channel = leaderChannelForProfile(snapshot.profile, snapshot.roles);
    state.channelExplicit = false;
    state.snapshot = snapshot;
    state.snapshotLoading = false;
    state.loadError = '';
    state.continueVisible = false;
    state.budgetDraft = '';
    state.budgetNotice = '';
    state.budgetSessionId = '';
    state.stopNotice = '';
    state.pendingSignature = '';
    state.pendingDraft = '';
    state.pendingDraftRequest = '';
    state.draftKeyRendered = '';
    resetTimeline();
    clearError();
    renderAll({ forceBottom: true });
    if (state.channel !== (snapshot.channel || 'group')) {
      await fetchSnapshotForCurrent({ forceBottom: true, channelChanged: true });
    }
    if (!state.loadError && state.snapshot?.channel === state.channel) {
      syncLocationFromState();
    }
    window.setTimeout(() => {
      if (state.snapshot && !els.messageInput.disabled) els.messageInput.focus();
    }, 30);
  }

  function closeNewSession() {
    if (state.newSessionBusy) return;
    state.newSessionOpen = false;
    if (els.newSessionDialog.open) els.newSessionDialog.close();
    document.body.classList.remove('dialog-open');
    restoreFocus(state.newSessionTrigger);
  }

  function restoreFocus(element) {
    if (element instanceof HTMLElement && document.contains(element)) {
      try {
        element.focus();
      } catch (_error) {
        /* Focus restoration is best effort. */
      }
    }
  }

  function openFileDialog(agentId, path) {
    if (!state.sessionId) return;
    state.fileTrigger = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    state.fileEpoch += 1;
    const epoch = state.fileEpoch;
    const sessionId = state.sessionId;
    const role = agentId ? roleName(agentId) : '团队';
    const filename = String(path || '').split('/').pop() || String(path || '');
    els.fileDialogTitle.textContent = filename || '文件预览';
    els.fileMeta.textContent = `${role} · ${path}`;
    els.fileContent.textContent = '';
    els.fileContent.scrollTop = 0;
    els.fileError.hidden = true;
    els.fileTruncated.hidden = true;
    els.fileLoading.hidden = false;
    els.fileDownload.href = fileUrl(agentId, path, true);
    els.fileDownload.download = filename;
    document.body.classList.add('dialog-open');
    if (!els.fileDialog.open) els.fileDialog.showModal();
    request(`/sessions/${encodeURIComponent(sessionId)}/file?agent_id=${encodeURIComponent(agentId)}&path=${encodeURIComponent(path)}`)
      .then((data) => {
        if (epoch !== state.fileEpoch || state.sessionId !== sessionId) return;
        els.fileLoading.hidden = true;
        els.fileContent.textContent = typeof data?.content === 'string' ? data.content : '';
        els.fileTruncated.hidden = data?.truncated !== true;
        if (data?.truncated === true) els.fileTruncated.textContent = FILE_LIMIT_NOTE;
      })
      .catch((error) => {
        if (epoch !== state.fileEpoch || state.sessionId !== sessionId) return;
        els.fileLoading.hidden = true;
        els.fileContent.textContent = '';
        els.fileError.hidden = false;
        els.fileError.textContent = friendlyError(error);
      });
  }

  function closeFileDialog() {
    state.fileEpoch += 1;
    if (els.fileDialog.open) els.fileDialog.close();
    document.body.classList.remove('dialog-open');
    restoreFocus(state.fileTrigger);
  }

  function clearErrorOnAction() {
    if (state.errorMessage) clearError();
  }

  function updateDrawerScrim() {
    const open = state.mobileRailOpen || state.inspectorOpen;
    if (els.drawerScrim) els.drawerScrim.hidden = !open;
    document.body.classList.toggle('drawer-open', open);
  }

  function applyDrawerState() {
    const railDrawer = mqRailDrawer.matches;
    const inspectorDrawer = mqInspectorDrawer.matches;
    const railOpen = railDrawer && state.mobileRailOpen;
    const inspectorOpen = inspectorDrawer && state.inspectorOpen;
    state.mobileRailOpen = railOpen;
    state.inspectorOpen = inspectorOpen;
    const anyOpen = railOpen || inspectorOpen;

    if (els.sessionRail) {
      els.sessionRail.classList.toggle('is-open', railOpen);
      if (railDrawer) {
        els.sessionRail.setAttribute('role', 'dialog');
        if (railOpen) els.sessionRail.setAttribute('aria-modal', 'true');
        else els.sessionRail.removeAttribute('aria-modal');
        els.sessionRail.setAttribute('aria-hidden', railOpen ? 'false' : 'true');
        els.sessionRail.toggleAttribute('inert', !railOpen);
      } else {
        els.sessionRail.removeAttribute('role');
        els.sessionRail.removeAttribute('aria-modal');
        els.sessionRail.removeAttribute('aria-hidden');
        els.sessionRail.toggleAttribute('inert', anyOpen);
      }
    }

    if (els.inspector) {
      els.inspector.classList.toggle('is-open', inspectorOpen);
      if (inspectorDrawer) {
        els.inspector.setAttribute('role', 'dialog');
        if (inspectorOpen) els.inspector.setAttribute('aria-modal', 'true');
        else els.inspector.removeAttribute('aria-modal');
        els.inspector.setAttribute('aria-hidden', inspectorOpen ? 'false' : 'true');
        els.inspector.toggleAttribute('inert', !inspectorOpen);
      } else {
        els.inspector.removeAttribute('role');
        els.inspector.removeAttribute('aria-modal');
        els.inspector.removeAttribute('aria-hidden');
        els.inspector.toggleAttribute('inert', anyOpen);
      }
    }

    if (els.workspace) els.workspace.toggleAttribute('inert', anyOpen);
    document.querySelector('.skip-link')?.toggleAttribute('inert', anyOpen);
    if (els.railToggle) els.railToggle.setAttribute('aria-expanded', railOpen ? 'true' : 'false');
    if (els.inspectorToggle) {
      els.inspectorToggle.setAttribute('aria-expanded', inspectorOpen ? 'true' : 'false');
    }
    updateDrawerScrim();
  }

  function setRailOpen(open, focus) {
    const next = Boolean(open) && mqRailDrawer.matches;
    if (next) state.inspectorOpen = false;
    state.mobileRailOpen = next;
    applyDrawerState();
    if (next && focus !== false) {
      window.setTimeout(() => els.railCloseBtn?.focus(), 20);
    }
  }

  function setInspectorOpen(open, focus) {
    const next = Boolean(open) && mqInspectorDrawer.matches;
    if (next) state.mobileRailOpen = false;
    state.inspectorOpen = next;
    applyDrawerState();
    if (next && focus !== false) {
      window.setTimeout(() => els.inspectorClose?.focus(), 20);
    }
  }

  function closeDrawers(options) {
    const opts = options || {};
    const railWasOpen = state.mobileRailOpen;
    const inspectorWasOpen = state.inspectorOpen;
    state.mobileRailOpen = false;
    state.inspectorOpen = false;
    applyDrawerState();
    if (opts.restoreFocus) {
      if (inspectorWasOpen) restoreFocus(els.inspectorToggle);
      else if (railWasOpen) restoreFocus(els.railToggle);
    }
  }

  function syncDrawersOnResize() {
    let focusTarget = null;
    if (!mqRailDrawer.matches && state.mobileRailOpen) {
      if (els.sessionRail?.contains(document.activeElement)) focusTarget = els.railToggle;
      state.mobileRailOpen = false;
    }
    if (!mqInspectorDrawer.matches && state.inspectorOpen) {
      if (els.inspector?.contains(document.activeElement)) focusTarget = els.inspectorToggle;
      state.inspectorOpen = false;
    }
    if (state.mobileRailOpen && state.inspectorOpen) {
      if (els.inspector?.contains(document.activeElement)) focusTarget = els.inspectorToggle;
      state.inspectorOpen = false;
    }
    applyDrawerState();
    if (focusTarget) restoreFocus(focusTarget);
  }

  function handleChannelKeyboard(event) {
    const tabs = Array.from(els.channelBar.querySelectorAll('[role="tab"]'));
    if (!tabs.length) return;
    const currentIndex = tabs.indexOf(document.activeElement);
    if (currentIndex < 0) return;
    let nextIndex = currentIndex;
    if (event.key === 'ArrowRight') nextIndex = (currentIndex + 1) % tabs.length;
    else if (event.key === 'ArrowLeft') nextIndex = (currentIndex - 1 + tabs.length) % tabs.length;
    else if (event.key === 'Home') nextIndex = 0;
    else if (event.key === 'End') nextIndex = tabs.length - 1;
    else return;
    event.preventDefault();
    const next = tabs[nextIndex];
    next.focus();
    next.click();
  }

  function bindEvents() {
    els.newSessionBtn?.addEventListener('click', openNewSession);
    els.newSessionTopBtn?.addEventListener('click', openNewSession);
    els.emptyAction?.addEventListener('click', () => {
      if (state.emptyActionMode === 'retry') {
        state.loadError = '';
        state.snapshotLoading = true;
        renderConversation();
        updateComposerAvailability();
        fetchSnapshotForCurrent({ forceBottom: true, channelChanged: true });
      } else {
        openNewSession();
      }
    });

    els.railToggle?.addEventListener('click', () => setRailOpen(!state.mobileRailOpen));
    els.railCloseBtn?.addEventListener('click', () => {
      closeDrawers({ restoreFocus: true });
    });
    els.inspectorToggle?.addEventListener('click', () => setInspectorOpen(!state.inspectorOpen));
    els.inspectorClose?.addEventListener('click', () => {
      closeDrawers({ restoreFocus: true });
    });
    els.drawerScrim?.addEventListener('click', () => {
      closeDrawers({ restoreFocus: true });
    });

    els.errorDismiss?.addEventListener('click', clearError);
    els.composerForm?.addEventListener('submit', submitMessage);
    els.messageInput?.addEventListener('input', () => {
      const key = currentDraftKey();
      if (key) state.drafts.set(key, els.messageInput.value);
      updateComposerAvailability();
    });
    els.messageInput?.addEventListener('compositionstart', () => {
      state.composing = true;
    });
    els.messageInput?.addEventListener('compositionend', () => {
      state.composing = false;
    });
    els.messageInput?.addEventListener('keydown', (event) => {
      if (event.key !== 'Enter' || event.shiftKey) return;
      if (event.isComposing || state.composing || event.keyCode === 229) return;
      event.preventDefault();
      if (!els.sendBtn.disabled) els.composerForm.requestSubmit();
    });
    els.sendBtn?.addEventListener('click', () => clearErrorOnAction());
    els.stopBtn?.addEventListener('click', stopSession);
    els.continueBtn?.addEventListener('click', async () => {
      if (!state.snapshot || !canRunExplicitly() || state.runBusy) return;
      const started = await runSession(state.sessionId, { auto: true, source: 'continue' });
      if (!started) {
        state.continueVisible = true;
        updateComposerAvailability();
      }
    });

    els.channelBar?.addEventListener('keydown', handleChannelKeyboard);

    els.conversationScroll?.addEventListener('scroll', () => {
      const near = isNearBottom();
      state.nearBottom = near;
      if (near) {
        state.unread = 0;
        updateJumpButton();
      }
    }, { passive: true });
    els.jumpLatest?.addEventListener('click', () => toBottom('smooth'));

    els.inspectorBody?.addEventListener('click', (event) => {
      const target = event.target instanceof Element ? event.target : null;
      if (!target) return;
      const channelButton = target.closest('[data-open-channel]');
      if (channelButton) {
        const channel = channelButton.getAttribute('data-open-channel');
        if (channel) {
          setInspectorOpen(false);
          switchChannel(channel);
        }
        return;
      }
      const previewButton = target.closest('[data-file-preview]');
      if (previewButton) {
        openFileDialog(
          previewButton.getAttribute('data-agent-id') || '',
          previewButton.getAttribute('data-file-path') || ''
        );
      }
    });

    els.newSessionClose?.addEventListener('click', closeNewSession);
    els.newSessionCancel?.addEventListener('click', closeNewSession);
    els.newSessionForm?.addEventListener('submit', createSessionFromForm);
    els.newSessionDialog?.addEventListener('cancel', (event) => {
      if (state.newSessionBusy) {
        event.preventDefault();
        return;
      }
      state.newSessionOpen = false;
      document.body.classList.remove('dialog-open');
    });
    els.newSessionDialog?.addEventListener('close', () => {
      if (!state.newSessionBusy) {
        state.newSessionOpen = false;
        document.body.classList.remove('dialog-open');
      }
    });
    els.newSessionDialog?.addEventListener('click', (event) => {
      if (event.target === els.newSessionDialog && !state.newSessionBusy) closeNewSession();
    });
    els.budgetMinus?.addEventListener('click', () => stepBudget(-1));
    els.budgetPlus?.addEventListener('click', () => stepBudget(1));
    els.budgetInput?.addEventListener('blur', normalizeBudgetValue);

    els.fileClose?.addEventListener('click', closeFileDialog);
    els.fileDialog?.addEventListener('cancel', () => {
      state.fileEpoch += 1;
      document.body.classList.remove('dialog-open');
    });
    els.fileDialog?.addEventListener('close', () => {
      document.body.classList.remove('dialog-open');
    });
    els.fileDialog?.addEventListener('click', (event) => {
      if (event.target === els.fileDialog) closeFileDialog();
    });

    document.addEventListener('keydown', (event) => {
      if (event.key !== 'Escape') return;
      if (document.querySelector('dialog[open]')) return;
      if (state.mobileRailOpen || state.inspectorOpen) {
        closeDrawers({ restoreFocus: true });
      }
    });

    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible') {
        schedulePoll(0);
        scheduleSessionRefresh();
        loadSessions({ silent: true });
      }
    });

    mqRailDrawer.addEventListener?.('change', syncDrawersOnResize);
    mqInspectorDrawer.addEventListener?.('change', syncDrawersOnResize);
    window.addEventListener('beforeunload', () => {
      if (state.pollTimer) window.clearTimeout(state.pollTimer);
      if (state.sessionRefreshTimer) window.clearTimeout(state.sessionRefreshTimer);
    });
  }

  async function init() {
    cacheElements();
    const deepLink = readDeepLink();
    state.sessionId = readSelectedSession();
    bindEvents();
    syncDrawersOnResize();
    setRailOpen(false, false);
    setInspectorOpen(false, false);
    renderSessions();
    renderHeader();
    renderConfigNotice();
    renderInspector();
    renderConversation();

    await Promise.all([
      loadConfig(),
      loadSessions()
    ]);

    const deepSession = deepLink.session && state.sessions.some(
      (session) => String(session.id) === deepLink.session
    )
      ? deepLink.session
      : '';
    if (deepSession) {
      await selectSession(deepSession, {
        initial: true,
        force: true,
        channel: deepLink.channel
      });
    } else if (state.sessionId) {
      await selectSession(state.sessionId, { initial: true, force: true });
    } else {
      renderAll();
    }
    schedulePoll();
  }

  init();
})();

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
  const FILE_LIMIT_NOTE = 'File is large; only the first 64 KiB is shown.';

  const ICONS = {
    terminal: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="2.5" y="4.5" width="19" height="15" rx="3"/><path d="m6.5 9 3 3-3 3M13 15h4"/></svg>',
    news: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 20a2 2 0 0 1-2-2V7h4m-2 13h14a3 3 0 0 0 3-3V4H6v14a2 2 0 0 1-2 2Z"/><path d="M10 8h7m-7 4h7m-7 4h4"/></svg>',
    chart: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 19v-4m5 4v-7m5 7v-5m5 5v-9M3 10l6-5 5 4 6-6m-5 0h5v5"/></svg>',
    outward: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 18 18 6M6.5 6H18v11.5"/></svg>',
    chevron: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 6 6 6-6 6"/></svg>',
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
    idle: 'Idle · 空闲',
    queued: 'Queued · 等待中',
    running: 'Running · 运行中',
    done: 'Done · 已结束',
    error: 'Error · 出错',
    paused: 'Paused · 已暂停',
    stopped: 'Stopped · 已停止'
  };

  const TASK_REVIEW_LABELS = {
    accepted: 'Accepted · 人工验收通过',
    rejected: 'Rejected · 人工验收未通过',
    unreviewed: 'Awaiting review · 待人工验收'
  };

  const ROLE_STATUS_LABELS = {
    idle: 'Idle · 空闲',
    ready: 'Ready · 就绪',
    available: 'Available · 可用',
    reserved: 'Reserved · 并行处理中',
    applied: 'Returned · 已返回',
    discarded: 'Discarded · 已暂停处理',
    active: 'Active · 进行中',
    working: 'Active · 进行中',
    running: 'Active · 进行中',
    busy: 'Active · 进行中',
    done: 'Done · 已完成',
    complete: 'Done · 已完成',
    completed: 'Done · 已完成',
    finished: 'Done · 已完成',
    delivered: 'Delivered · 已交付',
    waiting_human: 'Waiting for reply · 等待回复',
    budget_exhausted: 'Budget exhausted · 预算用尽',
    responded: 'Replied · 已回复',
    returned: 'Returned · 已返回',
    answered: 'Replied · 已回复',
    approved: 'Approved · 已批准',
    rejected: 'Rejected · 已拒绝',
    validated: 'Validated · 已验证',
    revoked: 'Revoked · 已撤销',
    published: 'Published · 已发布',
    imported: 'Imported · 已导入',
    reopened: 'Reopened · 已重新打开',
    yielded: 'Yielded · 已让出',
    ok: 'OK · 正常',
    error: 'Error · 出错',
    failed: 'Failed · 失败',
    paused: 'Paused · 已暂停',
    stopped: 'Stopped · 已停止',
    pending: 'Pending · 待处理',
    waiting: 'Queued · 等待中',
    queued: 'Queued · 等待中',
    blocked: 'Blocked · 受阻'
  };

  const ROLE_ID_LABELS = {
    lead: 'Lead',
    dev: 'Developer',
    qa: 'QA Engineer',
    release: 'Release Engineer',
    chief_editor: 'Chief Editor',
    reporter: 'Reporter',
    fact_checker: 'Fact Checker',
    editor: 'Editor',
    fund_manager: 'Fund Manager',
    research: 'Research Analyst',
    risk: 'Risk Analyst',
    marketing: 'Marketing'
  };

  const PROFILE_PRESENTATION = {
    scenario_1_software_engineering: {
      icon: 'terminal', short: 'Software Engineering', zh: '软件工程',
      label: 'Software Engineering Team',
      description: 'From requirements and implementation to testing and release, the team works together to deliver software.'
    },
    scenario_2_newsroom: {
      icon: 'news', short: 'Newsroom', zh: '新闻编辑室',
      label: 'Newsroom Team',
      description: 'From story selection and source checks to editing, the team works together on news reporting.'
    },
    scenario_3_securities_fund: {
      icon: 'chart', short: 'Investment Research', zh: '投资研究',
      label: 'Investment Research Team',
      description: 'From research and portfolio management to risk and market communication, the team works together on investment research.'
    }
  };

  const ACTIVITY_TYPE_LABELS = {
    message: 'Message',
    reply: 'Reply',
    run: 'Run',
    step: 'Step',
    tool: 'Tool',
    tool_call: 'Tool call',
    tool_observation: 'Tool call',
    tool_error: 'Tool error',
    delegation: 'Delegation',
    wave_attempt: 'Parallel work',
    parent_continuation: 'Follow-up',
    subtask_completed: 'Subtask complete',
    subtask_returned: 'Subtask returned',
    provider_error: 'Provider error',
    budget_exhausted: 'Budget exhausted · 预算用尽',
    task_started: 'Task started',
    group_message: 'Group message',
    human_message: 'Private message',
    human_request: 'Question',
    approval_request: 'Review request',
    finish_task: 'Delivery',
    assistant_response: 'Model reply',
    human_reply: 'Human reply',
    tool_approval: 'Review decision',
    task_retry: 'Task retry',
    session_revision: 'Task revision',
    result: 'Result',
    revision: 'Task revision',
    question: 'Question',
    approval: 'Review',
    review: 'Review',
    status: 'Status change',
    task: 'Task'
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

  const PROVIDER_LABEL_OVERRIDES = {
    deepseek: 'DeepSeek',
    school: 'School Gateway'
  };

  function normalizeProviderLabel(id, label) {
    const key = String(id || '').toLowerCase();
    if (PROVIDER_LABEL_OVERRIDES[key]) return PROVIDER_LABEL_OVERRIDES[key];
    const value = label ? String(label).trim() : '';
    if (!value || /[\u4e00-\u9fff]/.test(value)) return humanizeIdentifier(id, 'Model provider');
    return value;
  }

  const PREVIEW_KEY_LABELS = {
    path: 'Path',
    content: 'Content',
    command: 'Command',
    code: 'Code',
    diff: 'Diff',
    patch: 'Diff',
    target: 'Target',
    args: 'Args',
    action: 'Action',
    reason: 'Reason',
    tool: 'Tool',
    summary: 'Summary',
    files: 'Files · 文件',
    removed_files: 'Files removed from this branch · 将从分支移除的文件',
    commit: 'Frozen commit · 提交编号',
    remote_url: 'Target repository · 目标仓库',
    target_branch: 'Target branch · 目标分支',
    message: 'Message',
    preview: 'Preview',
    title: 'Title',
    url: 'URL'
  };

  const state = {
    config: null,
    configLoaded: false,
    configLoading: false,
    sessions: [],
    sessionsLoading: true,
    sessionsError: false,
    sessionId: null,
    detailView: 'overview',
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
    nextTaskBusy: false,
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
    newSessionGitEnabled: false,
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
      'homeView', 'teamChoices', 'recentBlock', 'recentList', 'sessionSearch',
      'detailSwitch', 'fileCount', 'sessionExtras',
      'sessionCount', 'sessionList', 'railToggle', 'workspaceTitle', 'topbarStatus',
      'workspaceSubtitle', 'topbarBudget', 'budgetUsed', 'budgetFill', 'providerChip',
      'newSessionTopBtn', 'inspectorToggle', 'errorBanner', 'errorText', 'errorDismiss',
      'configNotice', 'channelBar', 'conversationScroll', 'conversationLoading',
      'emptyState', 'emptyTitle', 'emptyText', 'emptyAction', 'thread', 'messageList',
      'activityHint', 'jumpLatest', 'jumpLatestCount', 'pendingRegion', 'composerArea',
      'continueBar', 'continueText', 'continueBtn', 'composerForm', 'composerChannel',
      'composerChannelText', 'composerHint', 'nextTaskHint', 'messageInput', 'sendState', 'stopBtn',
      'nextTaskBtn', 'nextTaskSlidesOption', 'nextTaskSlidesInput', 'sendBtn', 'inspector', 'inspectorClose', 'inspectorBody', 'newSessionDialog',
      'newSessionClose', 'newSessionForm', 'newSessionLoading', 'newSessionFields',
      'profileCards', 'profileEmpty', 'memorySourceSelect', 'taskInput', 'providerCards', 'providerEmpty',
      'enableWebInput', 'enableHtmlSlidesInput', 'requireApprovalInput', 'reviewerOptions', 'reviewerChoices',
      'gitOption', 'enableGitInput', 'gitOptionTarget',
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
      return new Intl.DateTimeFormat('en-GB', {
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
      return new Intl.DateTimeFormat('en-GB', {
        year: 'numeric',
        month: 'long',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
        hour12: false
      }).format(date);
    } catch (_error) {
      return date.toLocaleString('en-GB');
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
    if (diff >= 0 && diff < 60000) return 'Just now';
    if (diff >= 0 && diff < 3600000) return `${Math.max(1, Math.floor(diff / 60000))} min ago`;
    if (isSameDay(date, now)) return `Today ${formatClock(date)}`;
    const yesterday = new Date(now);
    yesterday.setDate(now.getDate() - 1);
    if (isSameDay(date, yesterday)) return `Yesterday ${formatClock(date)}`;
    try {
      return new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short' }).format(date);
    } catch (_error) {
      return date.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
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
    return ROLE_STATUS_LABELS[key] || englishFirstText(raw, 'Unknown status');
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
    if (!job) return 'Not started · 未开始';
    if (job.status === 'running' && job.pause_requested) return 'Stopping · 正在停止';
    if (!job.status) return 'Not started · 未开始';
    const key = String(job.status).toLowerCase();
    return JOB_STATUS_LABELS[key] || englishFirstText(job.status, 'Unknown status');
  }

  function hasQueuedWork(snapshot) {
    if (!snapshot?.summary) return false;
    if (snapshot.summary.active_item) return true;
    const queueLength = Number(snapshot.summary.queue_length);
    return Number.isFinite(queueLength) && queueLength > 0;
  }

  function taskTable(snapshot) {
    const tasks = snapshot?.summary?.tasks;
    return tasks && typeof tasks === 'object' && !Array.isArray(tasks) ? tasks : {};
  }

  function currentTaskId(snapshot) {
    const raw = snapshot?.current_task_id;
    const value = raw === undefined || raw === null || raw === '' ? '1' : raw;
    return String(value);
  }

  function currentTaskRecord(snapshot) {
    return taskTable(snapshot)[currentTaskId(snapshot)] || null;
  }

  function effectiveTaskStatus(task) {
    const status = String(task?.status || '').toLowerCase();
    if (task?.delivered === true || status === 'delivered') return 'delivered';
    return status;
  }

  function deliveredTaskIds(snapshot) {
    return Object.keys(taskTable(snapshot)).filter(
      (taskId) => effectiveTaskStatus(taskTable(snapshot)[taskId]) === 'delivered'
    );
  }

  function canStartNextTask(snapshot) {
    const source = snapshot || state.snapshot;
    return Boolean(source) &&
      state.channel === 'group' &&
      source.can_start_next_task === true;
  }

  function resetNewSessionResearchOptions() {
    if (els.enableWebInput) els.enableWebInput.checked = false;
    if (els.enableHtmlSlidesInput) els.enableHtmlSlidesInput.checked = false;
  }

  function controlIsAvailable(input) {
    if (!input || input.disabled === true || input.isConnected === false) return false;
    if (input.closest('[hidden], [aria-hidden="true"]')) return false;
    if (typeof input.checkVisibility === 'function' && input.checkVisibility() === false) return false;
    return true;
  }

  function newSessionResearchOptionSelected(input) {
    if (!input || input.checked !== true) return false;
    if (!state.newSessionOpen || els.newSessionDialog?.open !== true) return false;
    if (!els.newSessionFields || els.newSessionFields.hidden) return false;
    return controlIsAvailable(input);
  }

  function nextTaskHtmlSlidesRequested(snapshot) {
    const option = els.nextTaskSlidesOption;
    const input = els.nextTaskSlidesInput;
    if (!snapshot || !option || !input) return false;
    if (state.channel !== 'group' || !canStartNextTask(snapshot)) return false;
    if (option.hidden || input.checked !== true) return false;
    return controlIsAvailable(input);
  }

  function resetNextTaskHtmlSlides() {
    if (els.nextTaskSlidesInput) els.nextTaskSlidesInput.checked = false;
  }

  function deriveSessionState(snapshot) {
    if (!snapshot) return null;
    const taskId = currentTaskId(snapshot);
    if (snapshot.pending) {
      return {
        label: snapshot.pending.kind === 'approval' ? 'Pending review · 待审阅' : 'Pending reply · 待回复',
        tone: 'pending',
        taskId
      };
    }
    const waitingRole = safeArray(snapshot.roles)
      .find((role) => String(role?.status || '').toLowerCase() === 'waiting_human');
    if (waitingRole) return { label: 'Waiting for reply · 等待回复', tone: 'pending', taskId };
    if (snapshot.busy || snapshot.job?.status === 'running') {
      return {
        label: snapshot.job?.pause_requested ? 'Stopping · 正在停止' : 'Running · 运行中',
        tone: 'running',
        taskId
      };
    }
    const task = currentTaskRecord(snapshot);
    const taskStatus = effectiveTaskStatus(task);
    const taskDelivered = taskStatus === 'delivered';
    const taskBudgetExhausted = taskStatus === 'budget_exhausted';
    const taskFailed = taskStatus === 'failed';
    if (snapshot.summary?.budget?.exhausted_reason === 'review_budget') {
      return { label: 'Review budget too low · 复核额度不足', tone: 'error', taskId };
    }
    if (taskBudgetExhausted || (budgetStats(snapshot).exhausted && !taskDelivered)) {
      return { label: 'Budget exhausted · 预算用尽', tone: 'error', taskId };
    }
    if (snapshot.job?.status === 'error' && snapshot.job?.error?.code !== 'budget_exhausted') {
      return { label: 'Run error · 运行出错', tone: 'error', taskId };
    }
    if (taskFailed) return { label: 'Run failed · 执行失败', tone: 'error', taskId };
    if (taskDelivered) return { label: 'Delivered · 已交付', tone: 'done', taskId };
    if (taskStatus === 'waiting_human') return { label: 'Waiting for reply · 等待回复', tone: 'pending', taskId };
    if (taskStatus === 'paused') return { label: 'Paused · 已暂停', tone: 'paused', taskId };
    if (taskStatus === 'stopped') return { label: 'Stopped · 已停止', tone: 'paused', taskId };
    if (snapshot.job?.status === 'done') {
      if (hasQueuedWork(snapshot)) return { label: 'Waiting to continue · 等待继续', tone: 'pending', taskId };
      return { label: 'Waiting for a new message · 等待新消息', tone: 'idle', taskId };
    }
    if (snapshot.job?.status === 'paused') return { label: 'Paused · 已暂停', tone: 'paused', taskId };
    return { label: 'Ready · 就绪', tone: 'idle', taskId };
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

  function humanizeIdentifier(value, fallback) {
    const key = String(value || '').trim();
    if (!key) return fallback;
    return key.replace(/[_-]+/g, ' ').replace(/\b\w/g, (char) => char.toUpperCase());
  }

  function englishFirstText(value, fallback) {
    const text = value === null || value === undefined ? '' : String(value).trim();
    if (!text) return fallback;
    if (/[\u4e00-\u9fff]/.test(text)) return fallback;
    return text;
  }

  function profileLabel(id) {
    const profile = profileById(id);
    if (profile?.label) return profile.label;
    const presentation = PROFILE_PRESENTATION[String(id || '')];
    if (presentation?.label) return presentation.label;
    return humanizeIdentifier(id, 'Team session');
  }

  function providerLabel(id) {
    const provider = providerById(id);
    return provider?.label || normalizeProviderLabel(id, '');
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
    const fallback = fallbackRole ? String(fallbackRole).trim() : '';
    if (fallback) return englishFirstText(fallback, humanizeIdentifier(agentId, 'Role'));
    return humanizeIdentifier(agentId, 'Role');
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
    return channel === 'group' ? 'Group' : roleName(channel);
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

  function readDeepLink() {
    try {
      const params = new URLSearchParams(window.location.search || '');
      const session = params.get('session');
      const channel = params.get('channel');
      return {
        home: params.has('home'),
        session: session ? String(session).trim() : '',
        channel: channel ? String(channel).trim() : ''
      };
    } catch (_error) {
      return { session: '', channel: '' };
    }
  }

  function syncLocationFromState() {
    try {
      const url = new URL(window.location.href);
      if (!state.sessionId) {
        url.search = '?home';
        url.hash = '';
        window.history.replaceState(window.history.state, '', url.toString());
        return;
      }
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
    if (isSelfSender(sender)) return { name: 'You', isSelf: true, role: null };
    if (String(sender || '').toLowerCase() === 'system') {
      return { name: 'System', isSelf: false, role: null };
    }
    const role = roleById(sender);
    if (role) return { name: roleName(sender), isSelf: false, role };
    return { name: sender ? String(sender) : 'Unknown sender', isSelf: false, role: null };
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
    if (snapshot.can_retry_output_limit) return true;
    if (effectiveTaskStatus(currentTaskRecord(snapshot)) === 'failed') return false;
    return hasQueuedWork(snapshot) && (state.continueVisible ||
      ['paused', 'idle', 'done'].includes(snapshot.job?.status));
  }

  function shouldAutoRun(snapshot) {
    if (!snapshot) return false;
    if (!state.config?.allow_live) return false;
    if (!providerConfigured(snapshot.provider)) return false;
    if (snapshot.pending || waitingHumanRoles(snapshot).length > 0) return false;
    if (snapshot.busy || snapshot.job?.status === 'running') return false;
    if (budgetStats(snapshot).exhausted) return false;
    if (effectiveTaskStatus(currentTaskRecord(snapshot)) === 'failed') return false;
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
      throw new ApiError('Could not reach the local service. Make sure it is running. · 无法连接本地服务', 'network_error', 0);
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
    if (status === 400) return 'The request is incomplete. Check it and try again.';
    if (status === 403) return 'This action is not allowed.';
    if (status === 404) return 'The session or file could not be found.';
    if (status === 409) return 'Another operation is running in this session. Try again shortly.';
    if (status === 413) return 'The content is too large. Shorten it and try again.';
    if (status >= 500) return 'The local service is temporarily unavailable. Try again later.';
    return 'The operation did not complete. Try again shortly.';
  }

  function safeErrorMessage(message, fallback) {
    const value = message === null || message === undefined ? '' : String(message).trim();
    if (!value) return fallback;
    if (/[\u4e00-\u9fff]/.test(value) && !/[A-Za-z]/.test(value)) return fallback;
    return value;
  }

  function jobErrorText(error) {
    const code = String(error?.code || '').toLowerCase();
    if (code === 'interrupted_batch') {
      return 'Tool execution was interrupted. Check prior results before retrying from the command line. · 执行中断，请核对结果后再手动重试';
    }
    if (code === 'provider_output_limit') {
      return 'The model reply reached the single-response output limit. Work progress was saved.';
    }
    if (code === 'budget_exhausted' && error?.reason === 'review_budget') {
      return 'Too few turns for review and delivery. Progress saved. · 复核额度不足，进度已保存';
    }
    if (code === 'budget_exhausted') {
      return 'The request budget is exhausted. Raise it above to continue. · 请求预算已用尽';
    }
    if (code === 'retry_context_unavailable') {
      return 'No safe recovery context was found. Start a new session or send a new message in the role channel.';
    }
    if (code === 'job_failed' || code === 'internal_error') {
      return 'The run failed. Check the role channel status for details.';
    }
    return safeErrorMessage(error?.message, 'The task failed while running.');
  }

  function friendlyError(error) {
    if (!(error instanceof ApiError)) {
      return 'The operation did not complete. Try again shortly.';
    }
    if (error.status === 0) return error.message;
    if (error.status === 404) return 'The session or file no longer exists and may have been removed.';
    const code = String(error.code || '').toLowerCase();
    if (code === 'budget_not_increased') return 'The new budget must be higher than the current limit. · 新预算必须高于当前上限';
    if (code === 'retry_context_unavailable') {
      return safeErrorMessage(error.message, 'No safe recovery context was found. Start a new session or send a new message in the role channel.');
    }
    if (code === 'invalid_state') return 'The session state is invalid. Start a new session.';
    if (code === 'interrupted_batch') return jobErrorText(error);
    if (code === 'retry_channel_mismatch') return 'Send your clarification in the role channel that failed. · 请向失败的角色发送补充说明';
    if (code === 'provider_mismatch') return 'Model or provider changed. Restore the original settings or start a new session. · 模型配置不一致，已停止调用';
    if (code === 'provider_not_configured') return 'The selected model provider is not configured, so this cannot run. · 模型服务未配置';
    if (code === 'approval_in_progress') return 'This approval may already have run. Check its outcome before rejecting. · 此审批可能已执行，请先核对结果';
    if (code === 'stale_task') {
      return 'This session has already advanced to another task. Your text is still in the composer; refresh and try again. · 当前任务已变化。文字仍保留在输入框，请刷新后重试。';
    }
    if (code === 'task_not_delivered') {
      return 'The current task has not been delivered yet, so a next task cannot start. Ordinary Send revises the current task. · 当前题尚未交付，不能开始下一题；普通发送会修订当前题。';
    }
    if (code === 'task_delivered' || code === 'next_task_unavailable') {
      return 'There is no unstarted next task left. Ordinary Send revises the current task. · 没有可开始的下一题；普通发送会修订当前题。';
    }
    if (code === 'invalid_task' || code === 'invalid_expected_task_id') {
      return 'The next task request is incomplete. Your text is still in the composer. · 下一题请求不完整，文字仍保留在输入框。';
    }
    if (error.status === 409) {
      if (code === 'budget_exhausted' || /budget/i.test(error.message)) return 'The request budget is exhausted. Raise it explicitly in Team details. · 请求预算已用尽';
      if (code === 'waiting_human') return 'Please resolve the pending review or reply first. · 请先处理待审阅或待回复事项';
      if (code === 'task_busy' || code === 'job_busy') return 'The team is still working. Wait for it to finish, then try again. · 团队仍在处理，请完成后再试';
      return 'Another operation is running in this session. Try again shortly.';
    }
    if (code.includes('budget')) return 'The request budget is exhausted. Raise it explicitly in Team details. · 请求预算已用尽';
    if (code.includes('pending') || code.includes('hitl')) return 'Please resolve the pending review first. · 请先处理待审阅事项';
    if (code.includes('live') || code.includes('allow')) return 'Model access is not enabled, so this cannot run. · 模型未启用';
    if (code.includes('provider') || code.includes('credential')) return 'The selected model provider is not configured, so this cannot run. · 模型服务未配置';
    if (error.message) return safeErrorMessage(error.message, 'The operation did not complete. Try again shortly.');
    return 'The operation did not complete. Try again shortly.';
  }

  function showError(message) {
    const clean = String(message || 'The operation did not complete. Try again shortly.');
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

  function publicGitRemote(value) {
    if (typeof value !== 'string') return '';
    try {
      const url = new URL(value);
      if (url.origin !== 'https://github.com' || url.username || url.password || url.search || url.hash) return '';
      return url.href;
    } catch {
      return '';
    }
  }

  function normalizeConfig(raw) {
    const profiles = safeArray(raw?.profiles)
      .filter((profile) => profile && profile.id !== undefined && profile.id !== null)
      .map((profile) => {
        const id = String(profile.id);
        const presentation = PROFILE_PRESENTATION[id] || null;
        return {
          id,
          label: presentation?.label || englishFirstText(profile.label, humanizeIdentifier(id, 'Team')),
          description: presentation?.description || englishFirstText(profile.description, ''),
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
        label: normalizeProviderLabel(provider.id, provider.label),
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
        : AUTO_STEPS,
      git_available: raw?.git_available === true,
      git_remote_url: publicGitRemote(raw?.git_remote_url)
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
      if (!state.sessionId && !els.recentList.contains(document.activeElement)) renderRecentSessions();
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

  function sessionTitle(session) {
    // A pasted rich-text marker from the course handout has no visible glyph.
    return String(session.title || '').replace(/^[\uEC03\s]+/u, '') || 'Untitled session';
  }

  function teamIcon(id) {
    const icon = PROFILE_PRESENTATION[id]?.icon || 'users';
    return makeIcon(icon, 'team-icon team-' + icon);
  }

  function renderTeamChoices() {
    const cards = document.createDocumentFragment();
    for (const profile of safeArray(state.config?.profiles)) {
      const info = PROFILE_PRESENTATION[profile.id];
      const button = makeNode('button', 'team-choice');
      button.type = 'button';
      button.dataset.template = profile.id;
      button.append(teamIcon(profile.id), makeIcon('outward', 'team-link-icon'));
      const copy = makeNode('span', 'team-choice-copy');
      copy.appendChild(makeNode('strong', '', info?.short || profile.label));
      if (info?.zh) {
        const description = makeNode('span', 'team-choice-description', info.zh);
        description.lang = 'zh-CN';
        copy.appendChild(description);
      }
      const rolesInTeam = safeArray(profile.roles);
      const count = rolesInTeam.length;
      const roles = makeNode('span', 'team-choice-roles', count + (count === 1 ? ' role' : ' roles'));
      roles.prepend(makeIcon('users'));
      button.title = rolesInTeam.map((role) => roleDisplayLabel(role.agent_id, role.role)).join(' · ');
      button.append(copy, roles);
      button.addEventListener('click', () => openNewSession(profile.id));
      cards.appendChild(button);
    }
    els.teamChoices.replaceChildren(cards);
  }

  function renderRecentSessions() {
    const recent = state.sessions.slice(0, 4);
    els.recentBlock.hidden = recent.length === 0;
    const rows = document.createDocumentFragment();
    for (const session of recent) {
      const button = makeNode('button', 'recent-item');
      button.type = 'button';
      const title = sessionTitle(session);
      const name = makeNode('span', 'recent-title', title);
      name.title = title;
      const info = makeNode('span', 'recent-copy');
      info.append(name, makeNode('span', 'recent-profile', profileLabel(session.profile)));
      const status = session.busy ? 'running' : session.status;
      const badge = makeNode('span', 'status-pill tone-' + statusTone(status), statusLabel(status));
      badge.prepend(makeNode('span', 'status-pill-dot'));
      const date = session.updated_at || session.created_at;
      const time = makeNode('span', 'recent-time', formatRelative(date));
      time.title = formatDateTime(date);
      button.append(teamIcon(session.profile), info, badge, time, makeIcon('chevron'));
      button.addEventListener('click', () => selectSession(session.id));
      rows.appendChild(button);
    }
    els.recentList.replaceChildren(rows);
  }

  function showHome() {
    saveCurrentDraft();
    closeDrawers({ restoreFocus: false });
    state.sessionEpoch += 1;
    state.channelEpoch += 1;
    state.sessionId = null;
    state.snapshot = null;
    state.snapshotLoading = false;
    state.channel = 'group';
    state.channelExplicit = false;
    state.loadError = '';
    state.detailView = 'overview';
    saveSelectedSession(null);
    resetTimeline();
    clearError();
    syncLocationFromState();
    schedulePoll();
    renderAll();
    els.conversationScroll.scrollTop = 0;
    els.workspaceTitle.focus();
  }

  function renderSessions() {
    if (!els.sessionList) return;
    const query = els.sessionSearch.value.trim().toLowerCase();
    const sessions = query ? state.sessions.filter((session) => {
      const values = [sessionTitle(session), profileLabel(session.profile),
        PROFILE_PRESENTATION[session.profile]?.zh, providerLabel(session.provider)];
      return values.join(' ').toLowerCase().includes(query);
    }) : state.sessions;
    els.sessionCount.textContent = String(sessions.length);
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
    if (!sessions.length) {
      const empty = makeNode('p', 'rail-empty');
      empty.textContent = state.sessionsError ? 'Could not load sessions.'
        : query ? 'No matching sessions · 未找到会话' : 'No sessions yet · 暂无会话';
      els.sessionList.replaceChildren(empty);
      return;
    }
    const fragment = document.createDocumentFragment();
    const focusedId = els.sessionList.contains(document.activeElement)
      ? document.activeElement.dataset.sessionId : null;
    let restore = null;
    for (const session of sessions) {
      const active = session.id === state.sessionId;
      const item = makeNode('div', 'session-item-wrap');
      item.setAttribute('role', 'listitem');
      const button = makeNode('button', 'session-item' + (active ? ' is-active' : ''));
      button.type = 'button';
      button.dataset.sessionId = String(session.id);
      if (button.dataset.sessionId === focusedId) restore = button;
      button.setAttribute('aria-current', active ? 'true' : 'false');
      const busy = session.busy === true || session.status === 'running';
      const tone = busy ? 'running' : statusTone(session.status);

      const dot = makeNode('span', `session-state-dot tone-${tone}`);
      dot.setAttribute('aria-hidden', 'true');
      const body = makeNode('div', 'session-item-body');
      const title = makeNode('span', 'session-item-title');
      title.textContent = sessionTitle(session);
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
      button.append(teamIcon(session.profile), body, dot);
      const profileText = profileLabel(session.profile);
      button.title = `${sessionTitle(session)} · ${profileText}`;
      button.setAttribute(
        'aria-label',
        `${sessionTitle(session)} · ${profileText} · ${busy ? 'Running · 运行中' : statusLabel(session.status)} · ${formatRelative(session.updated_at || session.created_at)}`
      );
      button.addEventListener('click', () => selectSession(session.id));
      item.appendChild(button);
      fragment.appendChild(item);
    }
    els.sessionList.replaceChildren(fragment);
    restore?.focus({ preventScroll: true });
  }

  function renderHeader() {
    const snapshot = state.snapshot;
    els.appShell.classList.toggle('is-home', !state.sessionId);
    els.workspaceTitle.title = snapshot ? sessionTitle(snapshot) : '';
    if (!snapshot) {
      if (els.workspaceTitle) els.workspaceTitle.textContent = state.sessionId ? 'Team Workspace' : 'Workspace';
      if (els.workspaceSubtitle) {
        els.workspaceSubtitle.textContent = '团队工作台';
        els.workspaceSubtitle.removeAttribute('title');
      }
      if (els.topbarStatus) els.topbarStatus.hidden = true;
      if (els.providerChip) els.providerChip.hidden = true;
      if (els.topbarBudget) els.topbarBudget.hidden = true;
      document.title = 'Team Workspace · NLP Studio';
      return;
    }

    const title = sessionTitle(snapshot);
    const taskId = currentTaskId(snapshot);
    if (els.workspaceTitle) els.workspaceTitle.textContent = title;
    if (els.workspaceSubtitle) {
      const pieces = [profileLabel(snapshot.profile), `Task ${taskId}`];
      if (snapshot.provider) pieces.push(providerLabel(snapshot.provider));
      els.workspaceSubtitle.textContent = pieces.filter(Boolean).join(' · ');
      els.workspaceSubtitle.title = els.workspaceSubtitle.textContent;
    }
    document.title = `${title} · Team Workspace`;

    const sessionState = state.loadError
      ? { label: 'Load failed · 载入失败', tone: 'error', taskId }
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
        if (sessionState.taskId) {
          els.topbarStatus.dataset.taskId = sessionState.taskId;
          els.topbarStatus.setAttribute(
            'aria-label',
            `Current task ${sessionState.taskId}: ${sessionState.label}`
          );
          els.topbarStatus.title = `Current task ${sessionState.taskId} · 当前任务 ${sessionState.taskId}`;
        } else {
          delete els.topbarStatus.dataset.taskId;
          els.topbarStatus.removeAttribute('aria-label');
          els.topbarStatus.removeAttribute('title');
        }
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
      els.providerChip.title = 'Models are not enabled';
      els.providerChip.appendChild(makeIcon('alert'));
      els.providerChip.appendChild(makeNode('span', 'provider-name', 'Models not enabled'));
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
    const stateText = configured ? 'Configured' : 'Not configured';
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
    els.topbarBudget.title = 'Model requests used / budget · 请求用量与上限';
    els.topbarBudget.classList.toggle('is-exhausted', stats.exhausted);
    if (els.budgetUsed) {
      const usedText = stats.usedKnown ? String(stats.used) : '—';
      const maxText = stats.maxKnown ? String(stats.max) : '—';
      els.budgetUsed.textContent = `${usedText}/${maxText}`;
    }
    const ariaParts = [];
    ariaParts.push(stats.usedKnown ? `Used ${stats.used} requests` : 'Requests used unavailable');
    if (stats.maxKnown) ariaParts.push(`Limit ${stats.max} requests`);
    if (stats.remaining !== null) ariaParts.push(`Remaining ${stats.remaining} requests`);
    const budgetLabel = `Request budget: ${ariaParts.join(', ')}`;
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
        ? 'Models are not enabled. Sessions and messages are saved, but runs will not start automatically.'
        : 'Offline · No model calls. 会话仅保存在本机。';
      return;
    }
    if (state.snapshot && !providerConfigured(state.snapshot.provider)) {
      els.configNotice.hidden = false;
      els.configNotice.className = 'config-notice is-warning';
      els.configNotice.textContent = 'The selected model provider is not configured. Sessions and messages are saved, but runs will not start automatically.';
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
      delete els.channelBar.dataset.visibleChannel;
      els.channelBar.replaceChildren();
      return;
    }
    const focusedChannel = els.channelBar.contains(document.activeElement)
      ? document.activeElement.dataset.channel : '';
    els.channelBar.hidden = false;
    els.channelBar.replaceChildren();
    els.channelBar.setAttribute('role', 'tablist');
    els.channelBar.setAttribute('aria-label', 'Conversation channels');

    const groupTab = makeChannelTab({
      channel: 'group',
      label: 'Group',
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
    if (focusedChannel) activeTab?.focus({ preventScroll: true });
    if (activeTab && els.channelBar.dataset.visibleChannel !== state.channel) {
      els.channelBar.dataset.visibleChannel = state.channel;
      const bar = els.channelBar.getBoundingClientRect();
      const tab = activeTab.getBoundingClientRect();
      if (tab.right > bar.right || tab.left < bar.left) {
        els.channelBar.scrollLeft += tab.left - bar.left - (bar.width - tab.width) / 2;
      }
    }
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
      const title = `${options.label} · Private channel · ${statusLabel(options.status)}`;
      tab.title = title;
      tab.setAttribute('aria-label', title);
      const avatar = makeNode('span', `channel-avatar avatar-tone-${options.toneIndex || 0}`);
      avatar.textContent = firstCharacter(options.label);
      avatar.setAttribute('aria-hidden', 'true');
      tab.appendChild(avatar);
      tab.appendChild(makeNode('span', 'channel-label', options.label));
      tab.appendChild(makeIcon('lock', 'channel-lock'));
      const dot = makeNode('span', `channel-state-dot tone-${options.tone}`);
      dot.setAttribute('aria-hidden', 'true');
      tab.appendChild(dot);
    } else {
      tab.title = 'Group public channel';
      tab.setAttribute('aria-label', 'Group, public channel');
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
    applyDraftForCurrentChannel();
    const snapshot = state.snapshot;
    if (!snapshot) {
      els.composerArea.hidden = true;
      if (els.continueBar) els.continueBar.hidden = true;
      if (els.nextTaskBtn) els.nextTaskBtn.hidden = true;
      if (els.nextTaskHint) els.nextTaskHint.hidden = true;
      if (els.nextTaskSlidesOption) els.nextTaskSlidesOption.hidden = true;
      if (els.nextTaskSlidesInput) els.nextTaskSlidesInput.checked = false;
      return;
    }
    els.composerArea.hidden = false;

    if (els.composerChannel) {
      els.composerChannel.replaceChildren();
      els.composerChannel.className = 'composer-channel' + (state.channel === 'group' ? '' : ' is-private');
      els.composerChannel.appendChild(makeIcon(state.channel === 'group' ? 'users' : 'lock'));
      const label = state.channel === 'group'
        ? 'Group channel · Public messages'
        : channelRoleName(state.channel);
      els.composerChannel.appendChild(makeNode('span', 'composer-channel-text', label));
    }

    if (els.composerHint) {
      els.composerHint.textContent = 'Enter to send · Shift+Enter for a new line';
    }
    if (els.messageInput) {
      els.messageInput.placeholder = state.channel === 'group'
        ? 'Message the group…'
        : `Message ${channelRoleName(state.channel)} privately…`;
    }
    updateComposerAvailability();
    renderContinueBar();
  }

  function updateComposerAvailability() {
    const snapshot = state.snapshot;
    const showNextTask = canStartNextTask(snapshot);
    const taskId = snapshot ? currentTaskId(snapshot) : '1';
    if (els.nextTaskBtn) {
      els.nextTaskBtn.hidden = !showNextTask;
      els.nextTaskBtn.disabled = true;
      els.nextTaskBtn.dataset.taskId = taskId;
      els.nextTaskBtn.classList.toggle('is-loading', state.nextTaskBusy);
      const nextLabel = els.nextTaskBtn.querySelector('.next-task-label');
      if (nextLabel) {
        nextLabel.textContent = state.nextTaskBusy
          ? 'Starting next task… · 正在开始下一题'
          : 'Next task · 下一题';
      }
    }
    if (els.nextTaskHint) {
      els.nextTaskHint.hidden = !showNextTask;
      if (showNextTask) {
        els.nextTaskHint.textContent =
          `Ordinary Send revises Task ${taskId}. Use Next task to start a separate task. · 普通发送只会修订当前题；使用“下一题”启动独立任务。`;
      }
    }
    if (els.nextTaskSlidesOption) {
      els.nextTaskSlidesOption.hidden = !showNextTask;
      if (!showNextTask && els.nextTaskSlidesInput) {
        els.nextTaskSlidesInput.checked = false;
      }
    }
    if (!els.messageInput || !els.sendBtn) return;
    const compose = canCompose();
    const textReady = Boolean(els.messageInput.value.trim());
    if (els.nextTaskBtn && showNextTask) {
      els.nextTaskBtn.disabled = !compose || state.nextTaskBusy ||
        state.sendBusy || state.writeDepth > 0;
      const accessibleLabel = state.nextTaskBusy
        ? 'Starting the next task. · 正在开始下一题。'
        : textReady
          ? `Send this text as a separate next task in this team. Ordinary Send revises Task ${taskId}. · 将这段文字作为本团队的独立下一题启动；普通发送只会修订当前题。`
          : `Enter the next task text first. Use this action to start a separate next task in this team. · 请先输入下一题内容，再作为本团队的独立下一题启动。`;
      els.nextTaskBtn.setAttribute('aria-label', accessibleLabel);
      els.nextTaskBtn.title = accessibleLabel;
    }
    els.messageInput.disabled = !compose;
    els.sendBtn.disabled = !compose || !textReady || state.sendBusy || state.nextTaskBusy;
    els.sendBtn.classList.toggle('is-loading', state.sendBusy);
    const sendLabel = els.sendBtn.querySelector('.send-label');
    if (sendLabel) sendLabel.textContent = state.sendBusy ? 'Sending…' : 'Send · 发送';
    els.composerForm?.classList.toggle('is-disabled', !compose);

    if (els.stopBtn) {
      const busy = isBusySnapshot();
      els.stopBtn.hidden = !busy;
      els.stopBtn.disabled = state.writeDepth > 0 || state.stopBusy;
      els.stopBtn.classList.toggle('is-loading', state.stopBusy);
      els.stopBtn.textContent = state.stopBusy || snapshot?.job?.pause_requested ? 'Stopping…' : 'Stop · 停止';
    }

    if (els.sendState) {
      let text = 'Auto-runs after sending';
      if (!snapshot) text = '';
      else if (state.loadError) text = 'The session is not loaded yet, so sending is unavailable.';
      else if (state.snapshotLoading) text = 'Loading session…';
      else if (state.writeDepth > 0) text = 'Saving…';
      else if (hasPending()) {
        text = snapshot?.pending ? 'Resolve the pending review first. · 请先处理待审阅事项' : 'A role is waiting for your reply. Open the private chat to respond. · 等待你的回复';
      }
      else if (isBusySnapshot()) text = snapshot?.job?.pause_requested ? 'Stopping; you can send when it finishes.' : 'Auto run in progress; you can send when it finishes.';
      else if (budgetStats(snapshot).exhausted) text = 'Request budget exhausted. Raise it in Team details. · 请求预算已用尽';
      else if (!state.config) text = 'Loading model configuration…';
      else if (!state.config.allow_live) text = 'Models are not enabled; messages are saved only.';
      else if (!providerConfigured(snapshot.provider)) text = 'Model provider not configured; messages are saved only.';
      else if (showNextTask) text = `Send revises Task ${taskId}; Next task starts a separate task. · 普通发送修订当前题，“下一题”另起任务。`;
      els.sendState.textContent = text;
      els.sendState.hidden = !text;
    }

    const pendingButtons = document.querySelectorAll('[data-pending-action]');
    for (const button of pendingButtons) {
      button.disabled = state.writeDepth > 0 || state.replyBusy ||
        (button.dataset.pendingAction === 'approve' && snapshot?.pending?.execution_claimed === true);
      button.classList.toggle('is-loading', state.replyBusy);
    }
    const pendingInput = document.getElementById('pendingReplyInput');
    if (pendingInput) pendingInput.readOnly = state.writeDepth > 0;
    if (els.continueBtn) {
      const canContinue = canRunExplicitly();
      els.continueBar.hidden = !canContinue;
      els.continueBtn.disabled = state.writeDepth > 0 || state.runBusy;
      els.continueBtn.classList.toggle('is-loading', state.runBusy);
      els.continueBtn.textContent = state.runBusy ? 'Continuing…' : 'Continue run · 继续执行';
      if (els.continueText && canContinue) {
        els.continueText.textContent = state.runBusy
          ? 'Starting the automatic run…'
          : snapshot.can_retry_output_limit
            ? 'The last reply was truncated. Continue to retry with a higher output limit. Model charges may apply.'
            : 'Saved work is ready to continue.';
      }
    }
  }

  function renderContinueBar() {
    if (!els.continueBar) return;
    const show = canRunExplicitly();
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
    const home = !state.sessionId && !state.snapshotLoading && safeArray(state.config?.profiles).length > 0;
    els.homeView.hidden = !home;
    if (home) {
      els.thread.hidden = true;
      els.emptyState.hidden = true;
      els.conversationLoading.hidden = true;
      els.jumpLatest.hidden = true;
      renderTeamChoices();
      renderRecentSessions();
      return;
    }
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
      els.emptyTitle.textContent = 'This session did not load';
      els.emptyText.textContent = 'Check the local service and try again. Saved sessions will not be lost.';
      setEmptyAction('retry', 'Reload · 重新载入');
      return;
    }
    if (state.sessionId) {
      els.emptyTitle.textContent = 'Preparing the session';
      els.emptyText.textContent = 'Messages and team activity will appear here once the session loads.';
      setEmptyAction('retry', 'Reload · 重新载入');
      return;
    }
    if (state.sessions.length > 0) {
      els.emptyTitle.textContent = 'Choose a session';
      els.emptyText.textContent = 'Open an existing session on the left, or create a team and start a new task.';
      setEmptyAction('new', 'New team · 新建团队');
      return;
    }
    els.emptyTitle.textContent = 'Start a team task';
    els.emptyText.textContent = 'Choose a team template and paste a task brief; the team will start working together.';
    setEmptyAction('new', 'New team · 新建团队');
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
      els.emptyTitle.textContent = 'No public messages in the group yet';
      els.emptyText.textContent = 'Send a public message below. Private role chats and output files do not appear in the group; switch to a role channel to view private chats with the lead and private output.';
    } else {
      els.emptyTitle.textContent = `No messages with ${channelRoleName(state.channel)} yet`;
      els.emptyText.textContent = 'Messages entered below appear only in this private channel.';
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
      const avatar = makeNode('span', 'message-avatar avatar-self', 'You');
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
      privateBadge.appendChild(document.createTextNode('Private · 私密'));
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
    const name = activity.agent_id ? roleName(activity.agent_id) : 'Team';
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
      ? 'Tool error'
      : (ACTIVITY_TYPE_LABELS[typeKey] || 'Team activity');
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
      pending.execution_claimed,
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
      pending.kind === 'approval' ? 'Your decision is needed · 需要你的决定' : 'Your reply is needed · 需要你的回复'
    ));
    const meta = makeNode('div', 'pending-meta');
    const agent = makeNode('span', 'pending-agent');
    agent.textContent = pending.agent_id ? roleName(pending.agent_id) : 'Team role';
    meta.appendChild(agent);
    meta.appendChild(makeNode(
      'span',
      'pending-kind',
      pending.kind === 'approval' ? 'Run review' : 'Question awaiting reply'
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
      if (pending.execution_claimed) {
        body.appendChild(makeNode('p', 'job-note is-warning',
          'An earlier approval may already have run. Check its outcome before rejecting. Approval cannot be repeated.'));
      }
      body.appendChild(renderPreview(pending.preview));
    }

    const replyField = makeNode('div', 'pending-reply-field');
    const label = makeNode('label', 'field-label');
    label.htmlFor = 'pendingReplyInput';
    label.textContent = pending.kind === 'approval' ? 'Notes (optional)' : 'Your reply';
    const textarea = makeNode('textarea', 'pending-reply-input');
    textarea.id = 'pendingReplyInput';
    textarea.rows = 2;
    textarea.maxLength = 4000;
    textarea.placeholder = pending.kind === 'approval'
      ? 'Add a reason for approval or rejection…'
      : 'Write your reply…';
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
      reject.appendChild(document.createTextNode('Reject · 拒绝'));
      reject.addEventListener('click', () => submitPendingReply('reject', textarea, inlineError));
      const approve = makeNode('button', 'btn primary small');
      approve.type = 'button';
      approve.dataset.pendingAction = 'approve';
      approve.appendChild(makeIcon('check'));
      approve.appendChild(document.createTextNode('Approve · 批准'));
      approve.addEventListener('click', () => submitPendingReply('approve', textarea, inlineError));
      actions.appendChild(reject);
      actions.appendChild(approve);
    } else {
      const reply = makeNode('button', 'btn primary small');
      reply.type = 'button';
      reply.dataset.pendingAction = 'reply';
      reply.textContent = 'Send reply · 发送回复';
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
    titleWrap.appendChild(makeNode('h2', 'pending-title', 'Your reply is needed · 需要你的回复'));
    const meta = makeNode('div', 'pending-meta');
    meta.appendChild(makeNode('span', 'pending-agent', 'Private chat pending'));
    meta.appendChild(makeNode('span', 'pending-kind', 'Question'));
    titleWrap.appendChild(meta);
    headerMain.appendChild(titleWrap);
    header.appendChild(headerMain);
    card.appendChild(header);

    const body = makeNode('div', 'pending-body');
    body.appendChild(makeNode(
      'p',
      'pending-notice-text',
      'A role is waiting for your reply. Open the private chat to respond. · 等待你的回复'
    ));
    const list = makeNode('div', 'pending-notice-list');
    for (const role of roles) {
      const row = makeNode('div', 'pending-notice-row');
      const name = roleName(role.agent_id);
      row.appendChild(makeNode('span', 'pending-notice-role', name));
      const button = makeNode('button', 'btn primary small');
      button.type = 'button';
      button.textContent = 'Open private chat · 打开私聊';
      button.setAttribute('aria-label', `Open the pending question from ${name} in their private channel`);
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
    const gitPush = isGitPushPreview(preview);
    if (gitPush) {
      details.dataset.previewKind = 'git_push';
      details.dataset.gitPushPreview = 'true';
    }
    const summary = document.createElement('summary');
    summary.className = 'preview-summary';
    summary.appendChild(makeIcon('eye'));
    summary.appendChild(document.createTextNode(
      gitPush ? 'Git push preview · Git 推送预览' : 'Run preview'
    ));
    details.appendChild(summary);

    const content = makeNode('div', 'preview-content');
    if (gitPush) {
      content.appendChild(renderGitPushPreview(preview));
    } else if (preview && typeof preview === 'object' && !Array.isArray(preview)) {
      const entries = Object.entries(preview);
      if (!entries.length) {
        content.appendChild(makeNode('p', 'preview-empty', 'No further preview details.'));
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

  function isGitPushPreview(preview) {
    return Boolean(
      preview &&
      typeof preview === 'object' &&
      !Array.isArray(preview) &&
      String(preview.tool || '').trim().toLowerCase() === 'git_push'
    );
  }

  function renderGitPushPreview(preview) {
    const content = makeNode('div', 'preview-git-push');
    content.appendChild(renderPreviewEntry('remote_url', publicGitRemote(preview.remote_url)));
    content.appendChild(renderPreviewEntry('target_branch', preview.target_branch));
    content.appendChild(renderPreviewEntry('commit', preview.commit));
    for (const key of ['files', 'removed_files']) {
      const paths = preview[key];
      if (!Array.isArray(paths) || !paths.length) continue;
      const row = makeNode('div', 'preview-entry');
      row.appendChild(makeNode('div', 'preview-key', PREVIEW_KEY_LABELS[key]));
      const list = makeNode('ul', 'preview-file-list');
      for (const path of paths) list.appendChild(makeNode('li', 'preview-file-path', path));
      row.appendChild(list);
      content.appendChild(row);
    }
    if (preview.message) content.appendChild(renderPreviewEntry('message', preview.message));
    return content;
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
      showPendingError(errorNode, 'Write your reply first. · 请先写下你的回复');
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
        ? 'Reply sent; the run is continuing automatically.'
        : 'Reply sent. There is no work to continue automatically.');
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

  function snapshotGitTarget(snapshot) {
    const target = snapshot?.git_target;
    if (!target || typeof target !== 'object' || Array.isArray(target)) return null;
    const remote = typeof target.remote_url === 'string' ? target.remote_url.trim() : '';
    const safeRemote = publicGitRemote(remote);
    const branch = typeof target.branch === 'string' ? target.branch.trim() : '';
    if (!safeRemote && !branch) return null;
    return { remote_url: safeRemote, branch };
  }

  function renderGitTargetCard(snapshot) {
    const target = snapshotGitTarget(snapshot);
    if (!target) return null;
    const card = inspectorCard('Git target');
    card.dataset.gitTarget = 'true';
    const dl = makeNode('dl', 'meta-list');
    if (target.remote_url) dl.appendChild(metaRow('Repository', target.remote_url));
    if (target.branch) dl.appendChild(metaRow('Branch', target.branch));
    card.appendChild(dl);
    card.appendChild(makeNode(
      'p',
      'inspector-note',
      'Pushes to this repository and branch require your approval. · 推送到此仓库与分支需要你的审批。'
    ));
    return card;
  }

  function renderInspector() {
    const snapshot = state.snapshot;
    const view = state.detailView;
    els.detailSwitch.hidden = !snapshot;
    if (!snapshot || state.channel !== snapshot.channel) {
      els.inspectorBody.replaceChildren();
      els.fileCount.hidden = true;
      els.fileCount.textContent = '';
      return;
    }
    const fileCount = safeArray(snapshot.files).length;
    els.fileCount.hidden = fileCount === 0;
    els.fileCount.textContent = String(fileCount);
    for (const button of els.detailSwitch.querySelectorAll('button')) {
      button.setAttribute('aria-pressed', String(button.dataset.view === view));
    }

    // Polling should not interrupt budget entry, file actions or keyboard navigation.
    const focused = document.activeElement;
    const active = els.inspectorBody.contains(focused) ? focused : null;
    const sameSession = els.inspectorBody.dataset.session === String(snapshot.id);
    const expanded = sameSession && els.inspectorBody.querySelector('.budget-increase')?.open;
    const body = document.createDocumentFragment();
    if (view === 'files') {
      body.appendChild(renderFilesCard(snapshot));
    } else if (view === 'roles') {
      body.appendChild(renderRolesCard(snapshot));
    } else {
      body.appendChild(renderOverviewCard(snapshot));
      const gitCard = renderGitTargetCard(snapshot);
      if (gitCard) body.appendChild(gitCard);
      body.appendChild(renderJobCard(snapshot));
      if (expanded) {
        const increase = body.querySelector('.budget-increase');
        if (increase) increase.open = true;
      }
    }
    // Keep the existing controls and caret when a poll returns unchanged content.
    const current = els.inspectorBody.children;
    if (sameSession && current.length === body.children.length &&
        Array.from(current).every((node, i) => node.isEqualNode(body.children[i]))) return;
    els.inspectorBody.dataset.session = snapshot.id;
    els.inspectorBody.replaceChildren(body);
    if (active && sameSession) {
      const controls = els.inspectorBody.querySelectorAll('button, a, input, summary');
      const next = Array.from(controls).find((el) =>
        (active.id && el.id === active.id) ||
        (active.dataset.openChannel && el.dataset.openChannel === active.dataset.openChannel) ||
        (active.dataset.filePath && el.dataset.filePath === active.dataset.filePath) ||
        (active.href && el.href === active.href) ||
        (active.tagName === 'SUMMARY' && el.tagName === 'SUMMARY')
      );
      next?.focus({ preventScroll: true });
    }
  }

  function inspectorCard(title, extraClass) {
    const section = makeNode('section', 'inspector-card' + (extraClass ? ' ' + extraClass : ''));
    const head = makeNode('div', 'inspector-card-head');
    head.appendChild(makeNode('h3', '', title));
    section.appendChild(head);
    return section;
  }

  function renderTaskStatusBlock(snapshot) {
    const tasks = taskTable(snapshot);
    const currentId = currentTaskId(snapshot);
    const taskIds = Object.keys(tasks).filter((id) =>
      id === currentId || tasks[id]?.started_at || effectiveTaskStatus(tasks[id]) !== 'pending'
    );
    if (!taskIds.length) return null;
    taskIds.sort((a, b) => a.localeCompare(b, undefined, { numeric: true }));
    const block = makeNode('div', 'task-status-block');
    block.dataset.currentTaskId = currentId;
    const head = makeNode('div', 'task-status-head');
    head.appendChild(makeNode('h4', 'task-status-title', 'Task status'));
    head.appendChild(makeNode('span', 'task-status-count', `${taskIds.length} total`));
    block.appendChild(head);
    const list = makeNode('div', 'task-status-list');
    list.setAttribute('role', 'list');
    list.setAttribute('aria-label', 'Task delivery and human review');
    for (const taskId of taskIds) {
      const task = tasks[taskId] || {};
      const status = effectiveTaskStatus(task) || 'pending';
      const isCurrent = taskId === currentId;
      const row = makeNode('div', 'task-status-row' + (isCurrent ? ' is-current' : ''));
      row.setAttribute('role', 'listitem');
      row.dataset.taskId = taskId;
      row.dataset.currentTask = isCurrent ? 'true' : 'false';
      if (isCurrent) row.setAttribute('aria-current', 'step');
      const waitingForWork = isCurrent && status === 'running' && !snapshot.busy;
      const displayState = waitingForWork ? deriveSessionState(snapshot) : null;
      const taskLabel = displayState?.label || statusLabel(status);
      const parts = [`Task ${taskId}`, taskLabel];
      if (isCurrent) parts.push('current');
      else if (status === 'delivered') parts.push('previous');
      row.appendChild(makeNode('span', 'task-status-name', `Task ${taskId}`));
      row.appendChild(makeNode('span', `task-status-value tone-${displayState?.tone || statusTone(status)}`, taskLabel));
      if (isCurrent) {
        row.appendChild(makeNode('span', 'task-status-current', 'Current'));
      } else if (status === 'delivered') {
        row.appendChild(makeNode('span', 'task-status-previous', 'Previous'));
      }
      if (status === 'delivered') {
        const verdict = ['accepted', 'rejected'].includes(task.verdict) ? task.verdict : 'unreviewed';
        const reviewLabel = TASK_REVIEW_LABELS[verdict];
        const review = makeNode('span', 'task-status-review', reviewLabel);
        review.dataset.verdict = verdict;
        row.appendChild(review);
        parts.push(reviewLabel);
      }
      const measured = [];
      if (status !== 'pending' && Number.isInteger(task.requests_used)) {
        measured.push(`${task.requests_used} requests`);
      }
      const elapsed = Date.parse(task.finished_at) - Date.parse(task.started_at);
      if (Number.isFinite(elapsed) && elapsed >= 0) {
        measured.push(`${Math.round(elapsed / 1000)} s`);
      }
      if (measured.length) {
        const metrics = measured.join(' · ');
        row.appendChild(makeNode('span', 'task-status-metrics', metrics));
        parts.push(metrics);
      }
      row.setAttribute('aria-label', parts.join(', '));
      list.appendChild(row);
    }
    block.appendChild(list);
    block.appendChild(makeNode(
      'p',
      'task-status-note',
      'Human review is recorded separately after delivery. · 任务交付后，人工验收结论单独登记。'
    ));
    return block;
  }

  function renderOverviewCard(snapshot) {
    const card = inspectorCard('Session overview');
    card.dataset.currentTaskId = currentTaskId(snapshot);

    const profile = profileById(snapshot.profile);
    const dl = makeNode('dl', 'meta-list');
    dl.appendChild(metaRow('Team', profile?.label || profileLabel(snapshot.profile)));
    dl.appendChild(metaRow('Provider', providerLabel(snapshot.provider)));
    dl.appendChild(metaRow('Model', snapshot.model || providerModel(snapshot.provider) || '—'));

    card.appendChild(dl);
    const taskStatus = renderTaskStatusBlock(snapshot);
    if (taskStatus) card.appendChild(taskStatus);

    const stats = budgetStats(snapshot);
    const budget = makeNode('div', 'budget-block');
    const budgetHead = makeNode('div', 'budget-head');
    budgetHead.appendChild(makeNode('span', 'budget-label', 'Request budget'));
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
    ariaParts.push(stats.usedKnown ? `Used ${stats.used} requests` : 'Requests used unavailable');
    if (stats.maxKnown) ariaParts.push(`Limit ${stats.max} requests`);
    if (stats.remaining !== null) ariaParts.push(`Remaining ${stats.remaining} requests`);
    meter.setAttribute('aria-label', `Request budget: ${ariaParts.join(', ')}`);
    budget.appendChild(meter);
    let budgetHelp = 'Budget information is unavailable.';
    if (snapshot.summary?.budget?.exhausted_reason === 'review_budget' && stats.remaining !== null) {
      const required = safeArray(snapshot.summary?.peer_review?.reviewers).length + 2;
      budgetHelp = stats.remaining + ' requests remaining. Review and delivery need at least ' +
        required + ' turns. Progress saved. · 复核和交付至少需要 ' + required + ' 个回合，进度已保存。';
    } else if (stats.exhausted) {
      budgetHelp = 'The request budget is exhausted. Raise it below; used requests will not reset.';
    } else if (stats.usedKnown && stats.remaining !== null) {
      budgetHelp = `${stats.remaining} requests remaining.`;
    } else if (stats.usedKnown) {
      budgetHelp = `${stats.used} requests used; the budget limit is unavailable.`;
    } else if (stats.maxKnown && !stats.usedKnown) {
      budgetHelp = `Budget limit ${stats.max} requests; requests used is unavailable.`;
    }
    budget.appendChild(makeNode('p', 'budget-help', budgetHelp));
    appendBudgetIncrease(budget, snapshot, stats);
    card.appendChild(budget);

    const review = snapshot.summary?.peer_review;
    if (safeArray(review?.reviewers).length) {
      const roles = review.reviewers.map((id) => {
        const decision = review.decisions?.[id];
        return decision ? id + ' (' + humanizeIdentifier(decision) + ')' : id;
      });
      const status = humanizeIdentifier(review.status, 'Required');
      card.appendChild(makeNode('p', 'inspector-note review-status',
        'Draft review · ' + status + ' · ' + roles.join(', ')));
    }

    const policy = snapshot.execution_policy || null;
    if (policy) {
      const policyNote = policy.require_execution_approval
        ? 'Running Python requires your approval.'
        : 'Routine Python runs in a read-only, offline sandbox. Key operations and clarification questions pause for you.';
      card.appendChild(makeNode('p', 'inspector-note', policyNote));
    }

    if (!state.config?.allow_live) {
      card.appendChild(makeNode('p', 'inspector-note', 'Models are not enabled, so this session will not run automatically.'));
    } else if (!providerConfigured(snapshot.provider)) {
      card.appendChild(makeNode('p', 'inspector-note', 'The selected model provider is not configured, so it will not run.'));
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
    const wrapper = makeNode('details', 'budget-increase');
    wrapper.open = stats.exhausted || Boolean(state.budgetNotice);
    wrapper.appendChild(makeNode('summary', '', 'Increase budget · 提高预算'));
    const label = makeNode('label', 'sr-only', 'Increase request budget');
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
    input.value = state.budgetDraft;
    const button = makeNode('button', 'btn subtle small', state.budgetBusy ? 'Increasing…' : 'Increase budget and continue · 提高预算');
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
      wrapper.appendChild(makeNode('p', 'budget-help', `The provider budget limit of ${limits.max} requests has been reached.`));
    } else {
      wrapper.appendChild(makeNode(
        'p',
        'budget-help',
        `Set ${stats.max + 1}–${limits.max} requests; used requests are preserved.`
      ));
    }
    if (state.budgetNotice && state.budgetSessionId === sessionId) {
      wrapper.appendChild(makeNode('p', 'budget-notice', state.budgetNotice));
    }
    parent.appendChild(wrapper);
  }

  function parseBudget(value) {
    return /^\d+$/.test(value) && Number.isSafeInteger(Number(value)) ? Number(value) : NaN;
  }

  function validBudgetTarget(value, stats, limits) {
    const target = parseBudget(value);
    if (!stats.maxKnown) return false;
    return target > stats.max && target >= limits.min && target <= limits.max;
  }

  async function increaseBudget(sessionId, rawValue) {
    const snapshot = state.snapshot;
    if (!snapshot || String(snapshot.id) !== String(sessionId)) return;
    const stats = budgetStats(snapshot);
    const limits = budgetLimits();
    const target = parseBudget(rawValue);
    if (!validBudgetTarget(rawValue, stats, limits)) {
      showError(`The new budget must be greater than ${stats.max} and no more than ${limits.max} requests.`);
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
      const notice = safeErrorMessage(
        response?.budget_change?.message || response?.message,
        `Budget limit raised to ${target} requests.`
      );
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
    const jobTaskId = currentTaskId(snapshot);
    const card = inspectorCard(`${auto ? 'Auto run' : 'Batch run'} · Task ${jobTaskId}`);
    card.dataset.taskId = jobTaskId;
    const head = card.querySelector('.inspector-card-head');
    if (head) {
      head.appendChild(makeNode('span', `job-status tone-${statusTone(job.status)}`, jobStatusLabel(job)));
    }
    const stepsCompleted = Number.isFinite(Number(job.steps_completed)) ? Number(job.steps_completed) : 0;
    const maxSteps = Number.isFinite(Number(job.max_steps)) ? Number(job.max_steps) : 0;
    const detail = makeNode('div', 'job-steps');
    detail.appendChild(makeNode('span', '', auto ? 'Auto run steps' : 'Batch steps'));
    detail.appendChild(makeNode('strong', '', maxSteps > 0 ? `${stepsCompleted} / ${maxSteps}` : `${stepsCompleted}`));
    card.appendChild(detail);

    const meter = makeNode('progress', 'job-meter');
    setProgressMeter(meter, maxSteps > 0 ? stepsCompleted : null, maxSteps > 0 ? maxSteps : null);
    meter.setAttribute(
      'aria-label',
      maxSteps > 0
        ? `${auto ? 'Auto run' : 'Batch run'} progress: ${stepsCompleted} of ${maxSteps} steps complete`
        : `${auto ? 'Auto run' : 'Batch run'} progress: ${stepsCompleted} steps complete`
    );
    card.appendChild(meter);

    if (job.status === 'running') {
      const parallel = Number.isFinite(Number(job.max_parallel)) ? Number(job.max_parallel) : 1;
      card.appendChild(makeNode(
        'p',
        'job-note',
        auto
          ? `Auto run in progress: ${stepsCompleted} of up to ${maxSteps} steps complete, with up to ${parallel} running in parallel. It stops when complete, when your reply or approval is needed, when stopped, or when the budget runs out.`
          : `Running this batch: ${stepsCompleted}/${maxSteps} steps, with up to ${parallel} in parallel.`
      ));
    }
    if (job.pause_requested) {
      card.appendChild(makeNode('p', 'job-note', 'Stop requested; it takes effect after the current step.'));
    }
    if (job.status === 'paused') {
      card.appendChild(makeNode('p', 'job-note', 'The task is paused. You can send a new message or continue the run.'));
    }
    const task = currentTaskRecord(snapshot);
    const error = job.error || (effectiveTaskStatus(task) === 'failed' ? task.error : null);
    if (job.status === 'error' || error) {
      card.appendChild(makeNode('p', 'job-error', jobErrorText(error)));
    }
    if (budgetStats(snapshot).exhausted) {
      card.appendChild(makeNode('p', 'job-note is-warning', 'The request budget is exhausted. Raise it above to continue; cumulative usage will not reset.'));
    }
    if (state.stopNotice && snapshot.id === state.sessionId) {
      card.appendChild(makeNode('p', 'job-note', state.stopNotice));
    }
    return card;
  }

  function renderRolesCard(snapshot) {
    const card = inspectorCard('Team roles');
    const roles = safeArray(snapshot.roles);
    if (!roles.length) {
      card.appendChild(makeNode('p', 'inspector-empty', 'No role information yet.'));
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
        meta.appendChild(makeNode('span', 'role-turns', `${Number(role.turns)} turns`));
      }
      info.appendChild(meta);
      row.appendChild(info);
      if (state.channel !== role.agent_id) {
        const channelButton = makeNode('button', 'role-channel-btn');
        channelButton.type = 'button';
        channelButton.dataset.openChannel = String(role.agent_id);
        channelButton.textContent = 'Chat · 私聊';
        channelButton.setAttribute('aria-label', `Open the private channel for ${roleLabel}`);
        row.appendChild(channelButton);
      } else {
        row.classList.add('is-current');
        row.appendChild(makeNode('span', 'role-current', 'Current'));
      }
      list.appendChild(row);
    });
    card.appendChild(list);
    return card;
  }

  function renderFilesCard(snapshot) {
    const card = inspectorCard('Output files');
    const files = safeArray(snapshot.files);
    if (!files.length) {
      const empty = makeNode('div', 'files-empty');
      empty.appendChild(makeIcon('file'));
      if (state.channel === 'group') {
        empty.appendChild(makeNode('p', '', 'Private role output files are not shown in the group. Switch to a role channel to view private chats and output.'));
      } else {
        empty.appendChild(makeNode('p', '', 'No output files yet'));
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
      const name = makeNode('span', 'file-name', filename);
      name.title = path;
      info.appendChild(name);
      const meta = makeNode('div', 'file-meta-row');
      meta.appendChild(makeNode('span', '', agentId ? roleName(agentId) : 'Team'));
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
      preview.appendChild(document.createTextNode('Preview'));
      preview.setAttribute('aria-label', `Preview ${filename}`);
      actions.appendChild(preview);

      const download = document.createElement('a');
      download.className = 'file-action';
      download.href = fileUrl(agentId, path, true);
      download.download = filename;
      download.appendChild(makeIcon('download'));
      download.appendChild(document.createTextNode('Download'));
      download.setAttribute('aria-label', `Download ${filename}`);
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
      announce(snapshot.pending?.kind === 'approval' ? 'A new run review needs your attention.' : 'A new question needs your reply.');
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
    state.detailView = 'overview';
    els.inspectorBody.scrollTop = 0;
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
    resetNextTaskHtmlSlides();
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
    renderInspector();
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
    if (!state.snapshot || !canCompose() || state.sendBusy || state.nextTaskBusy) return;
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
      announce('Message sent.');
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
      announce('Message failed to send.');
      if (currentDraftKey() === key) els.messageInput.focus();
    } finally {
      state.sendBusy = false;
      updateComposerAvailability();
      if (currentDraftKey() === key) els.messageInput.focus();
    }
  }

  async function submitNextTask() {
    const snapshot = state.snapshot;
    if (!snapshot || !canStartNextTask(snapshot) || !canCompose() ||
        state.sendBusy || state.nextTaskBusy) return;
    const input = els.messageInput;
    const raw = input ? input.value : '';
    if (!raw.trim()) {
      input?.focus();
      return;
    }
    const sessionId = state.sessionId;
    const sessionEpoch = state.sessionEpoch;
    const channel = state.channel;
    const key = currentDraftKey();
    const expectedTaskId = currentTaskId(snapshot);
    const htmlSlidesRequested = nextTaskHtmlSlidesRequested(snapshot);
    state.drafts.set(key, raw);
    state.nextTaskBusy = true;
    updateComposerAvailability();
    try {
      const response = await queueWrite(() => request(
        `/sessions/${encodeURIComponent(sessionId)}/next-task`,
        {
          method: 'POST',
          body: {
            text: raw,
            expected_task_id: expectedTaskId,
            enable_html_slides: htmlSlidesRequested
          }
        }
      ));
      if (currentDraftKey() === key && input && input.value === raw) {
        state.drafts.delete(key);
        input.value = '';
        state.draftKeyRendered = key;
      }
      const stillSameSession = state.sessionId === sessionId && state.sessionEpoch === sessionEpoch;
      if (stillSameSession) resetNextTaskHtmlSlides();
      if (stillSameSession) {
        if (state.channel === channel) {
          applySnapshot(response, { source: 'next-task', forceBottom: true });
        } else {
          schedulePoll(0);
        }
      }
      announce(`Next task started; Task ${expectedTaskId} remains delivered.`);
      loadSessions({ silent: true });
      if (stillSameSession && shouldAutoRun(response)) {
        const started = await runSession(sessionId, { auto: true, source: 'next-task' });
        if (!started) state.continueVisible = true;
      }
    } catch (error) {
      if (currentDraftKey() === key) {
        state.drafts.set(key, input ? input.value : raw);
        if (input && !input.value.trim()) input.value = raw;
      }
      showError(friendlyError(error));
      announce('The next task did not start. Your text is still in the composer.');
      if (currentDraftKey() === key) input?.focus();
    } finally {
      state.nextTaskBusy = false;
      updateComposerAvailability();
      if (currentDraftKey() === key) input?.focus();
    }
  }

  async function runSession(sessionId, options) {
    const opts = typeof options === 'number'
      ? { steps: options, auto: false }
      : (options || {});
    const auto = opts.auto !== false;
    if (!sessionId || state.runBusy) return false;
    if (!state.config?.allow_live) {
      showError('Model access is not enabled, so this cannot run. · 模型未启用');
      return false;
    }
    if (state.sessionId === sessionId && state.snapshot && !providerConfigured(state.snapshot.provider)) {
      showError('The selected model provider is not configured, so this cannot run. · 模型服务未配置');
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
      announce(auto ? 'Automatic run started.' : 'Run started.');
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
          ? 'Stop requested; it takes effect after the current step.'
          : 'Stop requested.';
        renderHeader();
        renderComposer();
        renderInspector();
        schedulePoll(POLL_BUSY_MS);
      }
      announce('Stop requested.');
    } catch (error) {
      showError(friendlyError(error));
    } finally {
      state.stopBusy = false;
      updateComposerAvailability();
    }
  }

  function openNewSession(templateId = '') {
    if (state.newSessionBusy) return;
    closeDrawers({ restoreFocus: true });
    state.newSessionTrigger = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    state.newSessionOpen = true;
    state.newSessionBusy = false;
    state.newSessionLoading = false;
    state.newSessionProfiles = [];
    state.newSessionProviders = [];
    state.newSessionProfile = templateId;
    els.sessionExtras.open = false;
    state.newSessionProvider = '';
    state.newSessionGitEnabled = false;
    state.pendingSignature = '';
    els.newSessionForm.reset();
    els.reviewerChoices.replaceChildren();
    els.reviewerOptions.hidden = true;
    els.taskInput.value = '';
    els.sessionTitle.value = '';
    if (els.enableGitInput) els.enableGitInput.checked = false;
    if (els.gitOption) els.gitOption.hidden = true;
    if (els.gitOptionTarget) els.gitOptionTarget.textContent = '';
    resetNewSessionResearchOptions();
    resetNextTaskHtmlSlides();
    if (els.memorySourceSelect) els.memorySourceSelect.value = '';
    const limits = budgetLimits();
    if (els.budgetInput) {
      els.budgetInput.min = String(limits.min);
      els.budgetInput.max = String(limits.max);
      els.budgetInput.value = String(limits.default);
    }
    if (els.budgetHelp) {
      els.budgetHelp.textContent = `${limits.min}–${limits.max} requests, default ${limits.default}. Limits the total model requests for this session; usage accumulates and is not reset by a refresh.`;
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
    els.newSessionLoading.appendChild(makeNode('span', '', 'Loading team configuration…'));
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
          showNewSessionError('Could not refresh team configuration; using the last loaded configuration.');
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

  function applyGitOption(config) {
    if (!els.gitOption || !els.enableGitInput) return;
    const available = config?.git_available === true;
    els.gitOption.hidden = !available;
    if (els.gitOptionTarget) {
      els.gitOptionTarget.textContent = publicGitRemote(config?.git_remote_url) || 'Host-configured repository';
    }
    if (!available) {
      els.enableGitInput.checked = false;
      state.newSessionGitEnabled = false;
    } else {
      els.enableGitInput.checked = state.newSessionGitEnabled === true;
    }
  }

  function finishNewSessionConfig(config) {
    state.newSessionLoading = false;
    els.newSessionLoading.hidden = true;
    els.newSessionFields.hidden = false;
    state.newSessionProfiles = safeArray(config.profiles);
    state.newSessionProviders = safeArray(config.providers);
    if (!config.profiles.some((profile) => profile.id === state.newSessionProfile)) {
      state.newSessionProfile = config.profiles[0]?.id || '';
    }
    const school = config.providers.find((p) => p.id === 'school');
    // Keep other live providers opt-in even if only one is configured.
    state.newSessionProvider = config.allow_live
      ? (school?.configured === true ? school.id : '')
      : (school?.id || config.providers[0]?.id || '');
    applyGitOption(config);
    renderProfileCards();
    renderProviderCards();
    renderMemorySourceOptions();
    updateNewSessionNotice();
    els.createSessionBtn.disabled = !(state.newSessionProfile && state.newSessionProvider) || state.newSessionBusy;
    window.setTimeout(() => {
      if (state.newSessionOpen && !els.newSessionFields.hidden) {
        if (!mqRailDrawer.matches) els.taskInput.focus({ preventScroll: true });
        els.newSessionFields.parentElement.scrollTop = 0;
      }
    }, 30);
    renderHeader();
    renderConfigNotice();
  }

  function renderProfileCards() {
    els.profileCards.replaceChildren();
    const profiles = state.newSessionProfiles;
    els.profileEmpty.hidden = profiles.length > 0;
    if (!profiles.length) {
      els.profileEmpty.textContent = 'No team templates available.';
      return;
    }
    profiles.forEach((profile) => {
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
      head.appendChild(teamIcon(profile.id));
      const titleWrap = makeNode('div', 'profile-title-wrap');
      titleWrap.appendChild(makeNode('span', 'profile-name', profile.label));
      titleWrap.appendChild(makeNode('span', 'profile-count', `${safeArray(profile.roles).length} roles`));
      head.appendChild(titleWrap);
      const check = makeNode('span', 'profile-check');
      check.appendChild(makeIcon('check'));
      head.appendChild(check);
      inner.appendChild(head);
      if (profile.description) label.title = profile.description;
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
        roleList.appendChild(makeNode('span', 'profile-role-empty', 'Role information unavailable'));
      }
      inner.appendChild(roleList);
      label.appendChild(inner);
      els.profileCards.appendChild(label);
    });
    updateProfileSelection();
  }

  function updateProfileSelection() {
    const profile = state.newSessionProfiles.find((p) => p.id === state.newSessionProfile);
    const peers = safeArray(profile?.roles).slice(1);
    els.reviewerChoices.replaceChildren();
    els.reviewerOptions.hidden = !peers.length;
    for (const role of peers) {
      const label = makeNode('label', 'checkbox-row option-card');
      const input = makeNode('input', 'checkbox-input');
      input.type = 'checkbox';
      input.name = 'reviewers';
      input.value = role.agent_id;
      input.setAttribute('aria-describedby', 'reviewerHelp');
      label.append(input, makeNode('span', 'checkbox-title', roleDisplayLabel(role.agent_id, role.role)));
      els.reviewerChoices.appendChild(label);
    }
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
    const none = makeNode('option', '', 'Do not reuse memory');
    none.value = '';
    fragment.appendChild(none);
    for (const session of sessions) {
      const option = makeNode(
        'option',
        '',
        `${session.title ? String(session.title) : 'Untitled session'} · ${formatRelative(session.updated_at || session.created_at) || 'Existing session'}`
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
      els.providerEmpty.textContent = 'No model providers available.';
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
      info.appendChild(makeNode('span', 'provider-card-model', provider.model || 'Unnamed model'));
      inner.appendChild(info);
      const badge = makeNode(
        'span',
        `provider-config-badge ${provider.configured ? 'is-ready' : 'is-missing'}`,
        provider.configured ? 'Configured' : 'Not configured'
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
      note = 'Models are not enabled. Starting a task only creates and saves a session; models will not run.';
    } else if (!provider) {
      note = 'The school provider is not configured. Select a configured provider explicitly to run a task.';
    } else if (!provider.configured) {
      note = 'The selected model provider is not configured. Choose a configured provider before starting.';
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
      els.newSessionCostNote.textContent = 'The team runs automatically until it finishes, pauses or reaches its budget. Model calls may incur charges.';
    } else if (live) {
      els.newSessionCostNote.textContent = 'Starting a task with a configured provider may incur charges.';
    } else {
      els.newSessionCostNote.textContent = 'Models are disabled. Starting a task only saves a session.';
    }
    els.createSessionBtn.disabled = state.newSessionBusy ||
      state.newSessionLoading ||
      !state.newSessionProfile ||
      !state.newSessionProvider ||
      !state.newSessionProfiles.length ||
      !state.newSessionProviders.length;
  }

  function stepBudget(delta) {
    const limits = budgetLimits();
    let value = parseBudget(els.budgetInput.value);
    if (!Number.isFinite(value)) value = limits.min;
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
    const task = els.taskInput.value;
    if (!task.trim()) {
      showNewSessionError('Enter a task description first.');
      els.taskInput.focus();
      return;
    }
    if (!state.newSessionProfile) {
      showNewSessionError('Choose a team template.');
      return;
    }
    if (!state.newSessionProvider) {
      showNewSessionError('Choose a model provider.');
      return;
    }
    const maxRequests = parseBudget(els.budgetInput.value);
    const limits = budgetLimits();
    if (!Number.isFinite(maxRequests) || maxRequests < limits.min || maxRequests > limits.max) {
      showNewSessionError(`Enter a whole request budget between ${limits.min} and ${limits.max}.`);
      els.budgetInput.focus();
      return;
    }
    const title = els.sessionTitle.value.trim();
    const body = {
      profile: state.newSessionProfile,
      provider: state.newSessionProvider,
      task,
      max_requests: maxRequests,
      require_execution_approval: els.requireApprovalInput?.checked !== false,
      enable_web: newSessionResearchOptionSelected(els.enableWebInput),
      enable_html_slides: newSessionResearchOptionSelected(els.enableHtmlSlidesInput)
    };
    const reviewers = Array.from(els.reviewerChoices.querySelectorAll('input:checked'), (el) => el.value);
    if (reviewers.length) {
      if (maxRequests < reviewers.length + 2) {
        showNewSessionError('Reserve at least ' + (reviewers.length + 2) + ' requests for review and delivery.');
        els.budgetInput.focus();
        return;
      }
      body.reviewers = reviewers;
    }
    if (title) body.title = title;
    const memorySource = els.memorySourceSelect?.value;
    if (memorySource) body.memory_source_session_id = memorySource;
    if (state.config?.git_available === true) {
      body.enable_git = els.gitOption?.hidden !== true && els.enableGitInput?.checked === true;
    }

    state.newSessionBusy = true;
    els.createSessionBtn.disabled = true;
    els.createSessionBtn.classList.add('is-loading');
    els.createSessionBtn.textContent = 'Creating…';
    els.newSessionCancel.disabled = true;
    els.newSessionClose.disabled = true;
    try {
      const snapshot = await queueWrite(() => request('/sessions', { method: 'POST', body }));
      state.newSessionBusy = false;
      els.createSessionBtn.classList.remove('is-loading');
      resetNewSessionResearchOptions();
      resetNextTaskHtmlSlides();
      closeNewSession();
      await activateSession(snapshot);
      loadSessions({ silent: true });
      announce('Session created.');
      const activeSnapshot = state.snapshot;
      if (state.sessionId !== snapshot.id || activeSnapshot?.id !== snapshot.id ||
          activeSnapshot.provider !== body.provider) return;
      if (!state.loadError && shouldAutoRun(activeSnapshot)) {
        const started = await runSession(snapshot.id, { auto: true, source: 'create' });
        if (!started) state.continueVisible = true;
      } else {
        announce(state.config?.allow_live
          ? 'Session created. The selected model provider is not configured, so it did not run automatically.'
          : 'Session created. Models are not enabled, so it did not run automatically.');
      }
    } catch (error) {
      state.newSessionBusy = false;
      els.createSessionBtn.classList.remove('is-loading');
      els.createSessionBtn.textContent = 'Start task · 开始任务';
      els.newSessionCancel.disabled = false;
      els.newSessionClose.disabled = false;
      showNewSessionError(friendlyError(error));
      showError(friendlyError(error));
      updateNewSessionNotice();
    }
  }

  async function activateSession(snapshot) {
    if (!snapshot || !snapshot.id) return;
    saveCurrentDraft();
    state.sessionId = String(snapshot.id);
    state.detailView = 'overview';
    els.inspectorBody.scrollTop = 0;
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
    resetNextTaskHtmlSlides();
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
    const role = agentId ? roleName(agentId) : 'Team';
    const filename = String(path || '').split('/').pop() || String(path || '');
    els.fileDialogTitle.textContent = filename || 'File preview';
    els.fileMeta.textContent = filename === path ? role : `${role} · ${path}`;
    els.fileContent.textContent = '';
    els.fileContent.classList.toggle('is-source', /\.(py|js|html|css|json)$/i.test(path));
    els.fileContent.scrollTop = 0;
    els.fileContent.parentElement.scrollTop = 0;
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
    els.fileContent.textContent = '';
    els.fileMeta.textContent = '';
    els.fileDialogTitle.textContent = 'File preview';
    els.fileDownload.removeAttribute('href');
    els.fileDownload.removeAttribute('download');
    document.body.classList.remove('dialog-open');
    restoreFocus(state.fileTrigger);
    state.fileTrigger = null;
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
    els.sessionSearch.addEventListener('input', renderSessions);
    for (const link of document.querySelectorAll('.home-link, .brand-link')) {
      link.addEventListener('click', (event) => {
        if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        showHome();
      });
    }
    els.detailSwitch.addEventListener('click', (event) => {
      const button = event.target.closest('[data-view]');
      if (!button || button.dataset.view === state.detailView) return;
      state.detailView = button.dataset.view;
      renderInspector();
      els.inspectorBody.scrollTop = 0;
    });
    els.newSessionBtn?.addEventListener('click', () => openNewSession());
    els.newSessionTopBtn?.addEventListener('click', () => openNewSession());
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
    els.nextTaskBtn?.addEventListener('click', () => {
      clearErrorOnAction();
      submitNextTask();
    });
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
    els.enableGitInput?.addEventListener('change', () => {
      state.newSessionGitEnabled = state.config?.git_available === true &&
        els.enableGitInput.checked === true;
    });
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

    els.fileClose?.addEventListener('click', closeFileDialog);
    els.fileDialog?.addEventListener('cancel', (event) => {
      event.preventDefault();
      closeFileDialog();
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
    state.sessionId = deepLink.home ? null : readSelectedSession();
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

    const deepSession = !deepLink.home && deepLink.session && state.sessions.some(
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

<script setup lang="ts">
import { useQuery, useMutation, useQueryClient } from '@tanstack/vue-query'
import { chatApi, finetuneApi, ttsFinetune, wikiRagApi, githubReposApi, rssFeedsApi, siteFeedsApi, type TrainingConfig, type DatasetConfig, type VoiceSample, type WikiSearchResult, type KnowledgeCollection, type GitHubRepoProject, type GitHubProjectCreateData, type RSSFeed, type RSSFeedCreate, type SiteFeed, type SiteFeedCreate } from '@/api'
import {
  Sparkles,
  Upload,
  PlayCircle,
  StopCircle,
  RefreshCw,
  Trash2,
  CheckCircle2,
  AlertCircle,
  Database,
  Settings2,
  Loader2,
  FileJson,
  FolderOpen,
  Mic,
  User,
  MessageSquare,
  AudioWaveform,
  Edit3,
  Save,
  X,
  BookOpen,
  GraduationCap,
  ShieldAlert,
  FileText,
  Zap,
  Code2,
  Github,
  Cpu,
  Cloud,
  Search,
  FileUp,
  BookOpenCheck,
  Plus,
  FolderClosed,
  Rss,
  Globe,
  KeyRound,
  RefreshCcw,
  Lock,
} from 'lucide-vue-next'
import { ref, computed, watch, onUnmounted } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toast'
import { useConfirmStore } from '@/stores/confirm'
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
const queryClient = useQueryClient()
const authStore = useAuthStore()
const toast = useToastStore()
const confirmStore = useConfirmStore()

// Active tab
const activeTab = ref<'llm' | 'tts'>('llm')

// LLM sub-mode: local LoRA vs cloud AI knowledge
// Web role users only see Cloud AI
const llmMode = ref<'local' | 'cloud'>(!authStore.hasModule('speech') || authStore.isCloudMode ? 'cloud' : 'local')

// ============== Cloud AI (Wiki RAG) State ==============
const searchQuery = ref('')
const searchTopK = ref(3)
const searchResults = ref<WikiSearchResult[]>([])
const uploadingKnowledgeDoc = ref<File | null>(null)

// ============== Collections State ==============
const selectedCollectionId = ref<number | null>(null)
const showCreateCollectionDialog = ref(false)
const newCollectionName = ref('')
const newCollectionDescription = ref('')

// ============== LLM Training State ==============
const uploadingFile = ref<File | null>(null)
const trainingLog = ref<string[]>([])
const localConfig = ref<Partial<TrainingConfig>>({})
const datasetConfig = ref<Partial<DatasetConfig>>({
  owner_name: 'Артем Юрьевич',
  transcribe_voice: false,
  include_groups: false,
  output_name: 'dataset'
})
let logEventSource: { close: () => void } | null = null

// ============== Project Dataset State ==============
const projectDatasetConfig = ref({
  include_tz: true,
  include_faq: true,
  include_docs: true,
  include_escalation: true,
  include_code: true,
  github_repo_url: '',
  github_branch: 'main',
  output_name: 'project_dataset'
})
const projectDatasetResult = ref<{
  total_dialogs: number
  total_messages: number
  sources: Record<string, number>
} | null>(null)

// ============== TTS Training State ==============
const uploadingVoiceSamples = ref<File[]>([])
const editingSample = ref<string | null>(null)
const editingTranscript = ref('')
const ttsTrainingLog = ref<string[]>([])

// ============== LLM Queries ==============
const { data: statsData, refetch: refetchStats } = useQuery({
  queryKey: ['finetune-dataset-stats'],
  queryFn: () => finetuneApi.getDatasetStats(),
})

const { data: datasetsData, refetch: refetchDatasets } = useQuery({
  queryKey: ['finetune-datasets'],
  queryFn: () => finetuneApi.listDatasets(),
})

const { data: configData } = useQuery({
  queryKey: ['finetune-config'],
  queryFn: () => finetuneApi.getConfig(),
})

const { data: datasetConfigData } = useQuery({
  queryKey: ['finetune-dataset-config'],
  queryFn: () => finetuneApi.getDatasetConfig(),
})

const { data: processingStatusData, refetch: refetchProcessingStatus } = useQuery({
  queryKey: ['finetune-processing-status'],
  queryFn: () => finetuneApi.getProcessingStatus(),
  refetchInterval: (query) => query.state.data?.status?.is_running ? 1000 : false,
})

const { data: statusData, refetch: refetchStatus } = useQuery({
  queryKey: ['finetune-status'],
  queryFn: () => finetuneApi.getTrainingStatus(),
  refetchInterval: (query) => query.state.data?.status?.is_running ? 2000 : false,
})

const { data: adaptersData, refetch: refetchAdapters } = useQuery({
  queryKey: ['finetune-adapters'],
  queryFn: () => finetuneApi.listAdapters(),
})

// ============== Wiki RAG Queries ==============
const { data: wikiStatsData, refetch: refetchWikiStats } = useQuery({
  queryKey: ['wiki-rag-stats'],
  queryFn: () => wikiRagApi.getStats(),
  enabled: computed(() => activeTab.value === 'llm' && llmMode.value === 'cloud'),
})

const { data: wikiDocsData, refetch: refetchWikiDocs } = useQuery({
  queryKey: computed(() => ['wiki-rag-documents', selectedCollectionId.value]),
  queryFn: () => wikiRagApi.getDocuments(selectedCollectionId.value ?? undefined),
  enabled: computed(() => activeTab.value === 'llm' && llmMode.value === 'cloud'),
})

const { data: collectionsData, refetch: refetchCollections } = useQuery({
  queryKey: ['wiki-rag-collections'],
  queryFn: () => wikiRagApi.getCollections(),
  enabled: computed(() => activeTab.value === 'llm'),
})

// ============== TTS Queries ==============
const { data: ttsSamplesData, refetch: refetchTtsSamples } = useQuery({
  queryKey: ['tts-finetune-samples'],
  queryFn: () => ttsFinetune.getSamples(),
  enabled: computed(() => activeTab.value === 'tts'),
})

const { data: ttsConfigData } = useQuery({
  queryKey: ['tts-finetune-config'],
  queryFn: () => ttsFinetune.getConfig(),
  enabled: computed(() => activeTab.value === 'tts'),
})

const { data: ttsProcessingData, refetch: refetchTtsProcessing } = useQuery({
  queryKey: ['tts-finetune-processing'],
  queryFn: () => ttsFinetune.getProcessingStatus(),
  enabled: computed(() => activeTab.value === 'tts'),
  refetchInterval: (query) => query.state.data?.status?.is_running ? 1000 : false,
})

const { data: ttsTrainingData, refetch: refetchTtsTraining } = useQuery({
  queryKey: ['tts-finetune-training'],
  queryFn: () => ttsFinetune.getTrainingStatus(),
  enabled: computed(() => activeTab.value === 'tts'),
  refetchInterval: (query) => query.state.data?.status?.is_running ? 2000 : false,
})

const { data: ttsModelsData, refetch: refetchTtsModels } = useQuery({
  queryKey: ['tts-finetune-models'],
  queryFn: () => ttsFinetune.getTrainedModels(),
  enabled: computed(() => activeTab.value === 'tts'),
})

// Watch config data
watch(configData, (data) => {
  if (data?.config) {
    localConfig.value = { ...data.config }
  }
}, { immediate: true })

watch(datasetConfigData, (data) => {
  if (data?.config) {
    datasetConfig.value = { ...data.config }
  }
}, { immediate: true })

// ============== LLM Mutations ==============
const uploadMutation = useMutation({
  mutationFn: (file: File) => finetuneApi.uploadDataset(file),
  onSuccess: () => {
    refetchStats()
    refetchDatasets()
    uploadingFile.value = null
  },
})

const processMutation = useMutation({
  mutationFn: (config?: Partial<DatasetConfig>) => finetuneApi.processDataset(config),
  onSuccess: () => {
    refetchStats()
    refetchDatasets()
    refetchProcessingStatus()
  },
})

const saveConfigMutation = useMutation({
  mutationFn: (config: Partial<TrainingConfig>) => finetuneApi.setConfig(config),
  onSuccess: () => queryClient.invalidateQueries({ queryKey: ['finetune-config'] }),
})

const trainingDataset = ref('') // '' — the newest one
const trainingError = ref<string | null>(null)

const startTrainingMutation = useMutation({
  mutationFn: () => finetuneApi.startTraining(trainingDataset.value),
  onError: (e: Error) => { trainingError.value = e.message },
  onSuccess: (data) => {
    // Refusals (no free VRAM, no dataset) come as 200 with status "error"
    trainingError.value = data.status === 'ok' ? null : data.message
    if (trainingError.value) return
    refetchDatasets()
    refetchStatus()
    startLogStream()
  },
})

const stopTrainingMutation = useMutation({
  mutationFn: () => finetuneApi.stopTraining(),
  onSuccess: () => {
    refetchStatus()
    stopLogStream()
  },
})

const activateAdapterMutation = useMutation({
  mutationFn: (adapter: string) => finetuneApi.activateAdapter(adapter),
  onSuccess: () => refetchAdapters(),
})

const deleteAdapterMutation = useMutation({
  mutationFn: (name: string) => finetuneApi.deleteAdapter(name),
  onSuccess: () => refetchAdapters(),
})

const datasetCollectionId = ref<number | null>(null)
const collectionDatasetMessage = ref<{ ok: boolean; text: string } | null>(null)

const collectionDatasetMutation = useMutation({
  mutationFn: (id: number) => finetuneApi.datasetFromCollection(id),
  onError: (e: Error) => { collectionDatasetMessage.value = { ok: false, text: e.message } },
  onSuccess: (data) => {
    collectionDatasetMessage.value = { ok: data.status === 'ok', text: data.message }
    if (data.dataset) trainingDataset.value = data.dataset
    refetchStats()
    refetchDatasets()
  },
})

const projectKbMessage = ref<{ ok: boolean; text: string } | null>(null)

const syncProjectKbMutation = useMutation({
  mutationFn: () => wikiRagApi.syncProjectKb(),
  onError: (e: Error) => { projectKbMessage.value = { ok: false, text: e.message } },
  onSuccess: (data) => {
    const problem = data.reason ?? data.project?.reason
    projectKbMessage.value = problem
      ? { ok: false, text: problem }
      : { ok: true, text: `Вики: ${data.wiki?.documents ?? 0} документов, проект: ${data.project?.documents ?? 0}` }
    refetchCollections()
    refetchWikiDocs()
  },
})

const generateProjectMutation = useMutation({
  mutationFn: (config: typeof projectDatasetConfig.value) => finetuneApi.generateProjectDataset(config),
  onSuccess: (data) => {
    if (data.stats) {
      projectDatasetResult.value = data.stats
    }
    refetchStats()
    refetchDatasets()
  },
})

// ============== Wiki RAG Mutations ==============
const reloadWikiMutation = useMutation({
  mutationFn: () => wikiRagApi.reload(),
  onSuccess: () => {
    refetchWikiStats()
    refetchWikiDocs()
  },
})

const searchWikiMutation = useMutation({
  mutationFn: ({ query, topK }: { query: string; topK: number }) => wikiRagApi.search(query, topK, selectedCollectionId.value ?? undefined),
  onSuccess: (data) => {
    searchResults.value = data.results
  },
})

const uploadDocMutation = useMutation({
  mutationFn: (file: File) => wikiRagApi.uploadDocument(file, selectedCollectionId.value ?? undefined),
  onSuccess: () => {
    refetchWikiDocs()
    refetchWikiStats()
    refetchCollections()
    uploadingKnowledgeDoc.value = null
  },
})

const deleteDocMutation = useMutation({
  mutationFn: (id: number) => wikiRagApi.deleteDocument(id),
  onSuccess: () => {
    refetchWikiDocs()
    refetchWikiStats()
    refetchCollections()
  },
})

const createCollectionMutation = useMutation({
  mutationFn: (data: { name: string; description?: string }) => wikiRagApi.createCollection(data),
  onSuccess: () => {
    refetchCollections()
    showCreateCollectionDialog.value = false
    newCollectionName.value = ''
    newCollectionDescription.value = ''
  },
})

// Shared (owner_id null) vs private collections — only wiki managers (admins) change the owner.
const isWikiManager = computed(() => authStore.canManage('wiki'))

function canModifyCollection(col: KnowledgeCollection): boolean {
  return isWikiManager.value || (col.owner_id !== null && col.owner_id === authStore.user?.id)
}

const { data: ownerCandidates } = useQuery({
  queryKey: ['wiki-rag-collection-owners'],
  queryFn: () => chatApi.getShareableUsers(true),
  enabled: computed(() => isWikiManager.value && activeTab.value === 'llm' && llmMode.value === 'cloud'),
})

function ownerLabel(ownerId: number | null): string {
  if (ownerId === null) return 'Общая — видят все пользователи'
  const u = ownerCandidates.value?.users.find(x => x.id === ownerId)
  return `Личная — ${u ? u.display_name || u.username : `пользователь #${ownerId}`}`
}

const setCollectionOwnerMutation = useMutation({
  mutationFn: ({ id, ownerId }: { id: number; ownerId: number | null }) =>
    wikiRagApi.updateCollection(id, { owner_id: ownerId }),
  onSuccess: () => refetchCollections(),
})

function onCollectionOwnerChange(id: number, event: Event) {
  const value = (event.target as HTMLSelectElement).value
  setCollectionOwnerMutation.mutate({ id, ownerId: value === '' ? null : Number(value) })
}

const deleteCollectionMutation = useMutation({
  mutationFn: (id: number) => wikiRagApi.deleteCollection(id),
  onSuccess: () => {
    if (selectedCollectionId.value === deleteCollectionMutation.variables.value) {
      selectedCollectionId.value = null
    }
    refetchCollections()
    refetchWikiDocs()
  },
})

// ============== GitHub Repos Queries & Mutations ==============
const showGitHubRepoForm = ref(false)
const gitHubRepoFormData = ref<GitHubProjectCreateData>({
  name: '',
  github_owner: '',
  github_repo: '',
  github_token: '',
  branch: 'main',
})

const { data: gitHubReposData, refetch: refetchGitHubRepos } = useQuery({
  queryKey: ['github-repos'],
  queryFn: () => githubReposApi.listProjects(),
  enabled: computed(() => activeTab.value === 'llm' && llmMode.value === 'cloud'),
})

const gitHubRepos = computed(() => gitHubReposData.value?.projects || [])

const connectGitHubRepoMutation = useMutation({
  mutationFn: (data: GitHubProjectCreateData) => githubReposApi.createProject(data),
  onSuccess: (data) => {
    refetchGitHubRepos()
    refetchCollections()
    refetchWikiDocs()
    refetchWikiStats()
    showGitHubRepoForm.value = false
    gitHubRepoFormData.value = { name: '', github_owner: '', github_repo: '', github_token: '', branch: 'main' }
    toast.success(t('githubRepos.connectSuccess', { count: data.files_indexed }))
  },
  onError: (error: Error) => {
    toast.error(error.message || t('githubRepos.syncFail'))
  },
})

const syncGitHubRepoMutation = useMutation({
  mutationFn: (id: number) => githubReposApi.syncProject(id),
  onSuccess: (data) => {
    refetchGitHubRepos()
    refetchCollections()
    refetchWikiDocs()
    refetchWikiStats()
    if (data.changed) {
      toast.success(t('githubRepos.syncSuccess', { count: data.files_indexed || 0 }))
    } else {
      toast.info(t('githubRepos.syncUpToDate'))
    }
  },
  onError: () => {
    toast.error(t('githubRepos.syncFail'))
  },
})

const deleteGitHubRepoMutation = useMutation({
  mutationFn: (id: number) => githubReposApi.deleteProject(id),
  onSuccess: () => {
    refetchGitHubRepos()
    refetchCollections()
    refetchWikiDocs()
    refetchWikiStats()
    toast.success(t('githubRepos.deleteSuccess'))
  },
})

// ============== RSS Feeds Queries & Mutations ==============
const showRssFeedForm = ref(false)
const rssFeedFormData = ref<RSSFeedCreate>({
  name: '',
  url: '',
  collection_id: 0,
  fetch_full_text: true,
  verify_ssl: true,
  enabled: true,
})

const { data: rssFeedsData, refetch: refetchRssFeeds } = useQuery({
  queryKey: ['rss-feeds'],
  queryFn: () => rssFeedsApi.list(),
  enabled: computed(() => activeTab.value === 'llm' && llmMode.value === 'cloud'),
})

const rssFeeds = computed<RSSFeed[]>(() => rssFeedsData.value?.feeds || [])

const collectionNameById = computed(() => {
  const map: Record<number, string> = {}
  for (const c of collections.value) map[c.id] = c.name
  return map
})

const createRssFeedMutation = useMutation({
  mutationFn: (data: RSSFeedCreate) => rssFeedsApi.create(data),
  onSuccess: () => {
    refetchRssFeeds()
    showRssFeedForm.value = false
    rssFeedFormData.value = { name: '', url: '', collection_id: 0, fetch_full_text: true, verify_ssl: true, enabled: true }
    toast.success(t('rss.createSuccess'))
  },
  onError: (error: Error) => toast.error(error.message || t('rss.createFail')),
})

const syncRssFeedMutation = useMutation({
  mutationFn: (id: number) => rssFeedsApi.syncOne(id),
  onSuccess: () => {
    toast.info(t('rss.syncStarted'))
    setTimeout(() => { refetchRssFeeds(); refetchCollections() }, 4000)
  },
  onError: () => toast.error(t('rss.syncFail')),
})

const syncAllRssMutation = useMutation({
  mutationFn: () => rssFeedsApi.syncAll(),
  onSuccess: () => {
    toast.info(t('rss.syncAllStarted'))
    setTimeout(() => { refetchRssFeeds(); refetchCollections() }, 6000)
  },
})

const deleteRssFeedMutation = useMutation({
  mutationFn: (id: number) => rssFeedsApi.remove(id),
  onSuccess: () => {
    refetchRssFeeds()
    toast.success(t('rss.deleteSuccess'))
  },
})

const toggleRssFeedMutation = useMutation({
  mutationFn: ({ id, enabled }: { id: number; enabled: boolean }) =>
    rssFeedsApi.update(id, { enabled }),
  onSuccess: () => refetchRssFeeds(),
})

async function confirmDeleteRssFeed(feed: RSSFeed) {
  const ok = await confirmStore.confirm({
    title: t('rss.deleteConfirmTitle'),
    message: t('rss.deleteConfirmMessage', { name: feed.name }),
    confirmText: t('common.delete'),
    type: 'danger',
  })
  if (ok) deleteRssFeedMutation.mutate(feed.id)
}

function submitCreateRssFeed() {
  if (!rssFeedFormData.value.name.trim() || !rssFeedFormData.value.url.trim() || !rssFeedFormData.value.collection_id) return
  createRssFeedMutation.mutate({ ...rssFeedFormData.value })
}

// ============== Site knowledge feeds ==============
const showSiteFeedForm = ref(false)
const emptySiteFeed = (): SiteFeedCreate => ({ name: '', url: '', token: '', collection_id: 0, enabled: true })
const siteFeedFormData = ref<SiteFeedCreate>(emptySiteFeed())

const { data: siteFeedsData, refetch: refetchSiteFeeds } = useQuery({
  queryKey: ['site-feeds'],
  queryFn: () => siteFeedsApi.list(),
})
const siteFeeds = computed<SiteFeed[]>(() => siteFeedsData.value?.feeds || [])

const createSiteFeedMutation = useMutation({
  mutationFn: (data: SiteFeedCreate) => siteFeedsApi.create(data),
  onSuccess: (feed) => {
    refetchSiteFeeds()
    showSiteFeedForm.value = false
    siteFeedFormData.value = emptySiteFeed()
    toast.success(t('siteFeeds.createSuccess'))
    syncSiteFeedMutation.mutate(feed.id)
  },
  onError: (error: Error) => toast.error(error.message || t('siteFeeds.createFail')),
})

const syncSiteFeedMutation = useMutation({
  mutationFn: (id: number) => siteFeedsApi.sync(id),
  onSuccess: (r) => {
    if (r.error) toast.error(`${t('siteFeeds.syncFail')}: ${r.error}`)
    else toast.success(t('siteFeeds.syncDone', { created: r.created, updated: r.updated, deleted: r.deleted }))
    refetchSiteFeeds()
    refetchCollections()
  },
  onError: () => toast.error(t('siteFeeds.syncFail')),
})

const toggleSiteFeedMutation = useMutation({
  mutationFn: ({ id, enabled }: { id: number; enabled: boolean }) => siteFeedsApi.update(id, { enabled }),
  onSuccess: () => refetchSiteFeeds(),
})

const deleteSiteFeedMutation = useMutation({
  mutationFn: (id: number) => siteFeedsApi.remove(id),
  onSuccess: () => {
    refetchSiteFeeds()
    toast.success(t('siteFeeds.deleteSuccess'))
  },
})

async function confirmDeleteSiteFeed(feed: SiteFeed) {
  const ok = await confirmStore.confirm({
    title: t('siteFeeds.deleteConfirmTitle'),
    message: t('siteFeeds.deleteConfirmMessage', { name: feed.name }),
    confirmText: t('common.delete'),
    type: 'danger',
  })
  if (ok) deleteSiteFeedMutation.mutate(feed.id)
}

function submitCreateSiteFeed() {
  const f = siteFeedFormData.value
  if (!f.name.trim() || !f.url.trim() || !f.collection_id) return
  createSiteFeedMutation.mutate({ ...f, token: f.token?.trim() || undefined })
}

// ============== TTS Mutations ==============
const uploadTtsSampleMutation = useMutation({
  mutationFn: (file: File) => ttsFinetune.uploadSample(file),
  onSuccess: () => refetchTtsSamples(),
})

const deleteTtsSampleMutation = useMutation({
  mutationFn: (filename: string) => ttsFinetune.deleteSample(filename),
  onSuccess: () => refetchTtsSamples(),
})

const updateTranscriptMutation = useMutation({
  mutationFn: ({ filename, transcript }: { filename: string; transcript: string }) =>
    ttsFinetune.updateTranscript(filename, transcript),
  onSuccess: () => {
    refetchTtsSamples()
    editingSample.value = null
  },
})

const transcribeMutation = useMutation({
  mutationFn: () => ttsFinetune.transcribe(),
  onSuccess: () => refetchTtsProcessing(),
})

const prepareTtsDatasetMutation = useMutation({
  mutationFn: () => ttsFinetune.prepareDataset(),
  onSuccess: () => refetchTtsProcessing(),
})

const startTtsTrainingMutation = useMutation({
  mutationFn: () => ttsFinetune.startTraining(),
  onSuccess: () => refetchTtsTraining(),
})

const stopTtsTrainingMutation = useMutation({
  mutationFn: () => ttsFinetune.stopTraining(),
  onSuccess: () => refetchTtsTraining(),
})

// ============== LLM Computed ==============
const stats = computed(() => statsData.value?.stats)
const datasets = computed(() => datasetsData.value?.datasets || [])
const presets = computed(() => configData.value?.presets || {})
const status = computed(() => statusData.value?.status)
const processingStatus = computed(() => processingStatusData.value?.status)
const adapters = computed(() => adaptersData.value?.adapters || [])

const progressPercent = computed(() => {
  if (!status.value?.total_steps) return 0
  return Math.round((status.value.current_step / status.value.total_steps) * 100)
})

const processingPercent = computed(() => {
  if (!processingStatus.value?.total) return 0
  return Math.round((processingStatus.value.current / processingStatus.value.total) * 100)
})

const formattedEta = computed(() => {
  if (!status.value?.eta_seconds) return 'N/A'
  const minutes = Math.floor(status.value.eta_seconds / 60)
  const seconds = Math.floor(status.value.eta_seconds % 60)
  return `${minutes}m ${seconds}s`
})

// ============== Wiki RAG Computed ==============
const wikiStats = computed(() => wikiStatsData.value?.stats)
const wikiSourceFiles = computed(() => wikiStatsData.value?.source_files || [])
const wikiDocuments = computed(() => wikiDocsData.value?.documents || [])
const collections = computed(() => collectionsData.value?.collections || [])
const selectedCollection = computed(
  () => collections.value.find(c => c.id === selectedCollectionId.value) ?? null
)

// ============== TTS Computed ==============
const ttsSamples = computed(() => ttsSamplesData.value?.samples || [])
const ttsConfig = computed(() => ttsConfigData.value?.config)
const ttsProcessing = computed(() => ttsProcessingData.value?.status)
const ttsTraining = computed(() => ttsTrainingData.value?.status)
const ttsModels = computed(() => ttsModelsData.value?.models || [])

const samplesWithTranscript = computed(() => ttsSamples.value.filter(s => s.transcript))
const samplesWithoutTranscript = computed(() => ttsSamples.value.filter(s => !s.transcript))

const ttsProgressPercent = computed(() => {
  if (!ttsProcessing.value?.total) return 0
  return Math.round((ttsProcessing.value.current / ttsProcessing.value.total) * 100)
})

const ttsTrainingProgressPercent = computed(() => {
  if (!ttsTraining.value?.total_epochs) return 0
  return Math.round(((ttsTraining.value.current_epoch + (ttsTraining.value.current_step / 100)) / ttsTraining.value.total_epochs) * 100)
})

// ============== LLM Methods ==============
function handleFileSelect(event: Event) {
  const target = event.target as HTMLInputElement
  const file = target.files?.[0]
  if (file) {
    uploadingFile.value = file
  }
}

function uploadFile() {
  if (uploadingFile.value) {
    uploadMutation.mutate(uploadingFile.value)
  }
}

function applyPreset(presetName: string) {
  const preset = presets.value[presetName]
  if (preset) {
    localConfig.value = { ...localConfig.value, ...preset }
  }
}

function saveConfig() {
  saveConfigMutation.mutate(localConfig.value)
}

function processDataset() {
  processMutation.mutate(datasetConfig.value)
}

function startLogStream() {
  trainingLog.value = []
  logEventSource = finetuneApi.streamTrainingLog((data) => {
    if (data.type === 'log' && data.line) {
      trainingLog.value.push(data.line)
      if (trainingLog.value.length > 1000) {
        trainingLog.value = trainingLog.value.slice(-500)
      }
    }
  })
}

function stopLogStream() {
  if (logEventSource) {
    logEventSource.close()
    logEventSource = null
  }
}

// ============== Wiki RAG Methods ==============
function handleKnowledgeDocSelect(event: Event) {
  const target = event.target as HTMLInputElement
  const file = target.files?.[0]
  if (file) {
    uploadingKnowledgeDoc.value = file
  }
}

function uploadKnowledgeDoc() {
  if (uploadingKnowledgeDoc.value) {
    uploadDocMutation.mutate(uploadingKnowledgeDoc.value)
  }
}

function runWikiSearch() {
  if (searchQuery.value.trim()) {
    searchWikiMutation.mutate({ query: searchQuery.value, topK: searchTopK.value })
  }
}

function selectCollection(id: number | null) {
  selectedCollectionId.value = id
}

function submitCreateCollection() {
  if (newCollectionName.value.trim()) {
    createCollectionMutation.mutate({
      name: newCollectionName.value.trim(),
      description: newCollectionDescription.value.trim() || undefined,
    })
  }
}

function confirmDeleteCollection(col: KnowledgeCollection) {
  if (confirm(`Удалить коллекцию "${col.name}"? Документы останутся, но будут откреплены.`)) {
    deleteCollectionMutation.mutate(col.id)
  }
}

// ============== GitHub Repos Methods ==============
function submitConnectGitHubRepo() {
  const d = gitHubRepoFormData.value
  if (!d.name.trim() || !d.github_owner.trim() || !d.github_repo.trim()) return
  connectGitHubRepoMutation.mutate({
    ...d,
    github_token: d.github_token || undefined,
  })
}

async function confirmDeleteGitHubRepo(project: GitHubRepoProject) {
  const confirmed = await confirmStore.confirm({
    title: t('githubRepos.delete'),
    message: t('githubRepos.deleteConfirm', { name: `${project.github_owner}/${project.github_repo}` }),
    confirmText: t('githubRepos.delete'),
    type: 'danger',
  })
  if (confirmed) {
    deleteGitHubRepoMutation.mutate(project.id)
  }
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

// ============== TTS Methods ==============
function handleVoiceSampleSelect(event: Event) {
  const target = event.target as HTMLInputElement
  const files = target.files
  if (files) {
    uploadingVoiceSamples.value = Array.from(files)
  }
}

async function uploadVoiceSamples() {
  for (const file of uploadingVoiceSamples.value) {
    await uploadTtsSampleMutation.mutateAsync(file)
  }
  uploadingVoiceSamples.value = []
}

function startEditTranscript(sample: VoiceSample) {
  editingSample.value = sample.filename
  editingTranscript.value = sample.transcript
}

function saveTranscript() {
  if (editingSample.value) {
    updateTranscriptMutation.mutate({
      filename: editingSample.value,
      transcript: editingTranscript.value
    })
  }
}

function cancelEditTranscript() {
  editingSample.value = null
  editingTranscript.value = ''
}

function formatDuration(seconds: number): string {
  const mins = Math.floor(seconds / 60)
  const secs = Math.floor(seconds % 60)
  return `${mins}:${secs.toString().padStart(2, '0')}`
}

onUnmounted(() => {
  stopLogStream()
})
</script>

<template>
  <div class="space-y-6">
    <!-- Tab Selector -->
    <div class="flex gap-2 border-b border-border pb-4 tab-bar-scroll max-w-full whitespace-nowrap">
      <button
        :class="[
          'flex items-center gap-2 px-4 py-2 rounded-lg transition-colors',
          activeTab === 'llm' ? 'bg-primary text-primary-foreground' : 'bg-secondary hover:bg-secondary/80'
        ]"
        @click="activeTab = 'llm'"
      >
        <MessageSquare class="w-4 h-4" />
        LLM Training
      </button>
      <button
        v-if="authStore.hasModule('speech') && !authStore.isCloudMode"
        :class="[
          'flex items-center gap-2 px-4 py-2 rounded-lg transition-colors',
          activeTab === 'tts' ? 'bg-primary text-primary-foreground' : 'bg-secondary hover:bg-secondary/80'
        ]"
        @click="activeTab = 'tts'"
      >
        <AudioWaveform class="w-4 h-4" />
        TTS Training (Qwen3-TTS)
      </button>
    </div>

    <!-- ============== LLM TAB ============== -->
    <template v-if="activeTab === 'llm'">
      <!-- Local / Cloud AI Toggle (hidden for web/cloud — they only see Cloud AI) -->
      <div v-if="authStore.hasModule('speech') && !authStore.isCloudMode" class="bg-card rounded-lg border border-border p-4">
        <div class="grid grid-cols-2 gap-2 p-1 bg-secondary rounded-lg max-w-md">
          <button
            :class="[
              'px-4 py-2 rounded-lg transition-colors flex items-center justify-center gap-2',
              llmMode === 'local' ? 'bg-primary text-primary-foreground' : 'hover:bg-secondary/80'
            ]"
            @click="llmMode = 'local'"
          >
            <Cpu class="w-4 h-4" />
            Local (LoRA)
          </button>
          <button
            :class="[
              'px-4 py-2 rounded-lg transition-colors flex items-center justify-center gap-2',
              llmMode === 'cloud' ? 'bg-primary text-primary-foreground' : 'hover:bg-secondary/80'
            ]"
            @click="llmMode = 'cloud'"
          >
            <Cloud class="w-4 h-4" />
            Cloud AI
          </button>
        </div>
      </div>

      <!-- ====== LOCAL (LoRA) MODE ====== -->
      <template v-if="llmMode === 'local' && !authStore.isCloudMode">
      <!-- Project Dataset Generator -->
      <div class="bg-card rounded-lg border border-border">
        <div class="p-4 border-b border-border">
          <h2 class="text-lg font-semibold flex items-center gap-2">
            <GraduationCap class="w-5 h-5" />
            Датасет из проекта
          </h2>
          <p class="text-sm text-muted-foreground mt-1">
            Генерация обучающих данных из ТЗ, FAQ, документации и шаблонов эскалации
          </p>
        </div>

        <div class="p-4 space-y-4">
          <!-- Sources checkboxes -->
          <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
            <label class="flex items-center gap-3 p-3 rounded-lg border border-border hover:bg-secondary/50 cursor-pointer transition-colors">
              <input v-model="projectDatasetConfig.include_tz" type="checkbox" class="w-4 h-4 rounded" />
              <BookOpen class="w-5 h-5 text-blue-500 flex-shrink-0" />
              <div>
                <p class="text-sm font-medium">Продажные сценарии (ТЗ)</p>
                <p class="text-xs text-muted-foreground">Тарифы, возражения, кейсы, воронка</p>
              </div>
            </label>

            <label class="flex items-center gap-3 p-3 rounded-lg border border-border hover:bg-secondary/50 cursor-pointer transition-colors">
              <input v-model="projectDatasetConfig.include_faq" type="checkbox" class="w-4 h-4 rounded" />
              <MessageSquare class="w-5 h-5 text-green-500 flex-shrink-0" />
              <div>
                <p class="text-sm font-medium">FAQ из базы данных</p>
                <p class="text-xs text-muted-foreground">Типовые вопросы-ответы</p>
              </div>
            </label>

            <label class="flex items-center gap-3 p-3 rounded-lg border border-border hover:bg-secondary/50 cursor-pointer transition-colors">
              <input v-model="projectDatasetConfig.include_docs" type="checkbox" class="w-4 h-4 rounded" />
              <FileText class="w-5 h-5 text-purple-500 flex-shrink-0" />
              <div>
                <p class="text-sm font-medium">Техническая документация</p>
                <p class="text-xs text-muted-foreground">Установка, настройка, API, модели</p>
              </div>
            </label>

            <label class="flex items-center gap-3 p-3 rounded-lg border border-border hover:bg-secondary/50 cursor-pointer transition-colors">
              <input v-model="projectDatasetConfig.include_escalation" type="checkbox" class="w-4 h-4 rounded" />
              <ShieldAlert class="w-5 h-5 text-orange-500 flex-shrink-0" />
              <div>
                <p class="text-sm font-medium">Шаблоны эскалации</p>
                <p class="text-xs text-muted-foreground">Передача на старший уровень поддержки</p>
              </div>
            </label>

            <label class="flex items-center gap-3 p-3 rounded-lg border border-border hover:bg-secondary/50 cursor-pointer transition-colors md:col-span-2">
              <input v-model="projectDatasetConfig.include_code" type="checkbox" class="w-4 h-4 rounded" />
              <Code2 class="w-5 h-5 text-cyan-500 flex-shrink-0" />
              <div>
                <p class="text-sm font-medium">Код и документация проекта</p>
                <p class="text-xs text-muted-foreground">API endpoints, модели, README, wiki-pages (~1000+ пар)</p>
              </div>
            </label>
          </div>

          <!-- GitHub Repository Section -->
          <div class="p-4 border border-border rounded-lg">
            <h4 class="text-sm font-medium mb-3 flex items-center gap-2">
              <Github class="w-4 h-4" />
              Внешний репозиторий (опционально)
            </h4>
            <div class="space-y-3">
              <div>
                <label class="block text-xs text-muted-foreground mb-1">URL репозитория</label>
                <input
                  v-model="projectDatasetConfig.github_repo_url"
                  type="text"
                  placeholder="https://github.com/user/repo"
                  class="w-full px-3 py-2 bg-secondary rounded-lg text-sm"
                />
              </div>
              <div>
                <label class="block text-xs text-muted-foreground mb-1">Ветка</label>
                <input
                  v-model="projectDatasetConfig.github_branch"
                  type="text"
                  placeholder="main"
                  class="w-48 px-3 py-2 bg-secondary rounded-lg text-sm"
                />
              </div>
              <p class="text-xs text-muted-foreground">
                Поддерживаются публичные GitHub и GitLab репозитории. Будут спарсены все *.py и *.md файлы.
              </p>
            </div>
          </div>

          <!-- Output name -->
          <div>
            <label class="block text-sm mb-1">Имя выходного файла</label>
            <input
              v-model="projectDatasetConfig.output_name"
              type="text"
              placeholder="project_dataset"
              class="w-full px-3 py-2 bg-secondary rounded-lg text-sm max-w-xs"
            />
          </div>

          <!-- Result stats -->
          <div v-if="projectDatasetResult" class="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div class="p-3 bg-green-500/10 border border-green-500/20 rounded-lg">
              <p class="text-xs text-muted-foreground">Диалогов</p>
              <p class="text-xl font-bold text-green-500">{{ projectDatasetResult.total_dialogs }}</p>
            </div>
            <div class="p-3 bg-blue-500/10 border border-blue-500/20 rounded-lg">
              <p class="text-xs text-muted-foreground">Сообщений</p>
              <p class="text-xl font-bold text-blue-500">{{ projectDatasetResult.total_messages }}</p>
            </div>
            <div v-for="(count, source) in projectDatasetResult.sources" :key="source" class="p-3 bg-secondary rounded-lg">
              <p class="text-xs text-muted-foreground">{{ source }}</p>
              <p class="text-xl font-bold">{{ count }}</p>
            </div>
          </div>

          <!-- Error -->
          <div v-if="generateProjectMutation.error.value" class="flex items-center gap-2 p-3 bg-red-500/10 border border-red-500/20 rounded-lg text-red-500 text-sm">
            <AlertCircle class="w-4 h-4 flex-shrink-0" />
            {{ generateProjectMutation.error.value }}
          </div>

          <!-- Generate button -->
          <button
            :disabled="generateProjectMutation.isPending.value"
            class="flex items-center gap-2 px-4 py-2 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 disabled:opacity-50 transition-colors"
            @click="generateProjectMutation.mutate(projectDatasetConfig)">
            <Loader2 v-if="generateProjectMutation.isPending.value" class="w-4 h-4 animate-spin" />
            <Zap v-else class="w-4 h-4" />
            Сгенерировать датасет из проекта
          </button>
        </div>
      </div>

      <!-- Dataset from a knowledge collection -->
      <div class="bg-card rounded-lg border border-border">
        <div class="p-4 border-b border-border">
          <h2 class="text-lg font-semibold flex items-center gap-2">
            <FolderClosed class="w-5 h-5" />
            Датасет из коллекции знаний
          </h2>
          <p class="text-sm text-muted-foreground mt-1">
            Пары «вопрос — ответ» из разделов документов. При запуске обучения датасет собирается
            заново из текущего содержимого коллекции.
          </p>
        </div>
        <div class="p-4 space-y-3">
          <div class="flex flex-wrap items-center gap-2">
            <select v-model="datasetCollectionId" class="px-3 py-2 bg-secondary rounded-lg text-sm max-w-full">
              <option :value="null" disabled>Выберите коллекцию</option>
              <option v-for="col in collections" :key="col.id" :value="col.id">
                {{ col.name }} ({{ col.document_count }})
              </option>
            </select>
            <button
              :disabled="datasetCollectionId === null || collectionDatasetMutation.isPending.value"
              class="flex items-center gap-2 px-4 py-2 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 disabled:opacity-50 transition-colors"
              @click="datasetCollectionId !== null && collectionDatasetMutation.mutate(datasetCollectionId)">
              <Loader2 v-if="collectionDatasetMutation.isPending.value" class="w-4 h-4 animate-spin" />
              <Zap v-else class="w-4 h-4" />
              Собрать датасет
            </button>
          </div>
          <p v-if="collectionDatasetMessage" class="text-sm" :class="collectionDatasetMessage.ok ? 'text-green-500' : 'text-red-500'">
            {{ collectionDatasetMessage.text }}
          </p>
        </div>
      </div>

      <!-- Dataset Section (Telegram export) -->
      <div class="bg-card rounded-lg border border-border">
        <div class="p-4 border-b border-border">
          <h2 class="text-lg font-semibold flex items-center gap-2">
            <Database class="w-5 h-5" />
            Dataset (Telegram Export)
          </h2>
        </div>

        <div class="p-4 space-y-4">
          <!-- Upload -->
          <div class="border-2 border-dashed border-border rounded-lg p-6 text-center">
            <Upload class="w-8 h-8 mx-auto text-muted-foreground mb-2" />
            <p class="text-sm text-muted-foreground mb-4">Upload Telegram export (result.json)</p>
            <input id="file-upload" type="file" accept=".json" class="hidden" @change="handleFileSelect" />
            <label for="file-upload" class="inline-block px-4 py-2 bg-secondary rounded-lg cursor-pointer hover:bg-secondary/80 transition-colors">
              Select File
            </label>
            <div v-if="uploadingFile" class="mt-4">
              <p class="text-sm">{{ uploadingFile.name }} ({{ (uploadingFile.size / 1024 / 1024).toFixed(2) }} MB)</p>
              <button
:disabled="uploadMutation.isPending.value" class="mt-2 px-4 py-2 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 disabled:opacity-50 transition-colors"
                @click="uploadFile">
                <Loader2 v-if="uploadMutation.isPending.value" class="w-4 h-4 animate-spin inline mr-2" />
                Upload
              </button>
            </div>
          </div>

          <!-- Datasets List -->
          <div v-if="datasets.length" class="space-y-2">
            <h3 class="text-sm font-medium flex items-center gap-2">
              <FolderOpen class="w-4 h-4" />
              Available Datasets
            </h3>
            <div class="border border-border rounded-lg divide-y divide-border">
              <div v-for="dataset in datasets" :key="dataset.path" class="flex items-center justify-between p-3 hover:bg-secondary/50">
                <div class="flex items-center gap-3">
                  <FileJson class="w-5 h-5 text-muted-foreground" />
                  <div>
                    <p class="font-medium text-sm">{{ dataset.name }}</p>
                    <p class="text-xs text-muted-foreground">{{ dataset.size_mb }} MB</p>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- Stats -->
          <div v-if="stats" class="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div class="p-4 bg-secondary rounded-lg">
              <p class="text-sm text-muted-foreground">Sessions</p>
              <p class="text-2xl font-bold">{{ stats.total_sessions }}</p>
            </div>
            <div class="p-4 bg-secondary rounded-lg">
              <p class="text-sm text-muted-foreground">Messages</p>
              <p class="text-2xl font-bold">{{ stats.total_messages }}</p>
            </div>
            <div class="p-4 bg-secondary rounded-lg">
              <p class="text-sm text-muted-foreground">Tokens</p>
              <p class="text-2xl font-bold">{{ stats.total_tokens?.toLocaleString() }}</p>
            </div>
            <div class="p-4 bg-secondary rounded-lg">
              <p class="text-sm text-muted-foreground">File Size</p>
              <p class="text-2xl font-bold">{{ stats.file_size_mb }} MB</p>
            </div>
          </div>

          <!-- Dataset Config -->
          <div class="border border-border rounded-lg p-4 space-y-4">
            <h3 class="text-sm font-medium flex items-center gap-2">
              <Settings2 class="w-4 h-4" />
              Настройки обработки
            </h3>
            <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label class="block text-sm mb-1 flex items-center gap-1">
                  <User class="w-3 h-3" />
                  Имя владельца (assistant)
                </label>
                <input
v-model="datasetConfig.owner_name" type="text" placeholder="Артем Юрьевич"
                  class="w-full px-3 py-2 bg-secondary rounded-lg text-sm" />
              </div>
              <div>
                <label class="block text-sm mb-1">Имя выходного файла</label>
                <input
v-model="datasetConfig.output_name" type="text" placeholder="dataset"
                  class="w-full px-3 py-2 bg-secondary rounded-lg text-sm" />
              </div>
            </div>
            <div class="flex flex-wrap gap-4">
              <label class="flex items-center gap-2 cursor-pointer">
                <input v-model="datasetConfig.transcribe_voice" type="checkbox" class="w-4 h-4 rounded" />
                <Mic class="w-4 h-4" />
                <span class="text-sm">Расшифровывать голосовые (Whisper)</span>
              </label>
              <label class="flex items-center gap-2 cursor-pointer">
                <input v-model="datasetConfig.include_groups" type="checkbox" class="w-4 h-4 rounded" />
                <span class="text-sm">Включать групповые чаты</span>
              </label>
            </div>
          </div>

          <!-- Processing Status -->
          <div v-if="processingStatus?.is_running" class="border border-primary/50 bg-primary/5 rounded-lg p-4 space-y-3">
            <div class="flex items-center gap-2">
              <Loader2 class="w-4 h-4 animate-spin text-primary" />
              <span class="text-sm font-medium">{{ processingStatus.stage }}</span>
            </div>
            <div class="h-2 bg-secondary rounded-full overflow-hidden">
              <div class="h-full bg-primary transition-all" :style="{ width: `${processingPercent}%` }" />
            </div>
          </div>

          <button
:disabled="processMutation.isPending.value || processingStatus?.is_running" class="flex items-center gap-2 px-4 py-2 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 disabled:opacity-50 transition-colors"
            @click="processDataset">
            <Loader2 v-if="processMutation.isPending.value" class="w-4 h-4 animate-spin" />
            <FileJson v-else class="w-4 h-4" />
            Обработать Telegram Export
          </button>
        </div>
      </div>

      <!-- Training Config -->
      <div class="bg-card rounded-lg border border-border">
        <div class="p-4 border-b border-border flex items-center justify-between">
          <h2 class="text-lg font-semibold flex items-center gap-2">
            <Settings2 class="w-5 h-5" />
            Training Configuration
          </h2>
          <button
:disabled="saveConfigMutation.isPending.value" class="px-4 py-2 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 disabled:opacity-50 transition-colors"
            @click="saveConfig">
            Save Config
          </button>
        </div>
        <div class="p-4">
          <div class="mb-6">
            <h3 class="text-sm font-medium mb-2">Presets</h3>
            <div class="flex gap-2">
              <button
v-for="(_, name) in presets" :key="name" class="px-3 py-1.5 bg-secondary rounded-lg hover:bg-secondary/80 transition-colors text-sm"
                @click="applyPreset(name as string)">
                {{ name }}
              </button>
            </div>
          </div>
          <div class="grid grid-cols-2 md:grid-cols-3 gap-4">
            <div>
              <label class="block text-sm mb-1">LoRA Rank</label>
              <input v-model.number="localConfig.lora_rank" type="number" class="w-full px-3 py-2 bg-secondary rounded-lg" />
            </div>
            <div>
              <label class="block text-sm mb-1">LoRA Alpha</label>
              <input v-model.number="localConfig.lora_alpha" type="number" class="w-full px-3 py-2 bg-secondary rounded-lg" />
            </div>
            <div>
              <label class="block text-sm mb-1">Batch Size</label>
              <input v-model.number="localConfig.batch_size" type="number" class="w-full px-3 py-2 bg-secondary rounded-lg" />
            </div>
            <div>
              <label class="block text-sm mb-1">Learning Rate</label>
              <input v-model.number="localConfig.learning_rate" type="number" step="0.00001" class="w-full px-3 py-2 bg-secondary rounded-lg" />
            </div>
            <div>
              <label class="block text-sm mb-1">Epochs</label>
              <input v-model.number="localConfig.num_epochs" type="number" class="w-full px-3 py-2 bg-secondary rounded-lg" />
            </div>
            <div>
              <label class="block text-sm mb-1">Max Seq Length</label>
              <input v-model.number="localConfig.max_seq_length" type="number" class="w-full px-3 py-2 bg-secondary rounded-lg" />
            </div>
          </div>
        </div>
      </div>

      <!-- Training Status -->
      <div class="bg-card rounded-lg border border-border">
        <div class="p-4 border-b border-border flex items-center justify-between">
          <h2 class="text-lg font-semibold flex items-center gap-2">
            <PlayCircle class="w-5 h-5" />
            Training
          </h2>
          <div class="flex gap-2">
            <button
v-if="!status?.is_running" :disabled="startTrainingMutation.isPending.value" class="flex items-center gap-2 px-4 py-2 bg-green-600 text-white rounded-lg hover:bg-green-700 disabled:opacity-50 transition-colors"
              @click="startTrainingMutation.mutate()">
              <PlayCircle class="w-4 h-4" />
              Start
            </button>
            <button
v-else :disabled="stopTrainingMutation.isPending.value" class="flex items-center gap-2 px-4 py-2 bg-red-600 text-white rounded-lg hover:bg-red-700 disabled:opacity-50 transition-colors"
              @click="stopTrainingMutation.mutate()">
              <StopCircle class="w-4 h-4" />
              Stop
            </button>
          </div>
        </div>
        <div class="p-4">
          <div v-if="!status?.is_running" class="mb-4 space-y-2">
            <label class="block text-sm">Датасет для обучения</label>
            <select v-model="trainingDataset" class="px-3 py-2 bg-secondary rounded-lg text-sm max-w-full">
              <option value="">Самый свежий</option>
              <option v-for="d in datasets.filter((x) => x.name.endsWith('.jsonl'))" :key="d.path" :value="d.name">
                {{ d.name }} ({{ d.size_mb }} MB)
              </option>
            </select>
            <p v-if="trainingError" class="text-sm text-red-500">{{ trainingError }}</p>
          </div>
          <div v-if="status?.is_running" class="space-y-4">
            <div>
              <div class="flex justify-between text-sm mb-1">
                <span>Progress</span>
                <span>{{ status.current_step }} / {{ status.total_steps }} ({{ progressPercent }}%)</span>
              </div>
              <div class="h-2 bg-secondary rounded-full overflow-hidden">
                <div class="h-full bg-primary transition-all" :style="{ width: `${progressPercent}%` }" />
              </div>
            </div>
            <div class="grid grid-cols-2 md:grid-cols-4 gap-4">
              <div>
                <p class="text-sm text-muted-foreground">Epoch</p>
                <p class="font-medium">{{ status.current_epoch }} / {{ status.total_epochs }}</p>
              </div>
              <div>
                <p class="text-sm text-muted-foreground">Loss</p>
                <p class="font-medium">{{ status.loss?.toFixed(4) }}</p>
              </div>
              <div>
                <p class="text-sm text-muted-foreground">Learning Rate</p>
                <p class="font-medium">{{ status.learning_rate?.toExponential(2) }}</p>
              </div>
              <div>
                <p class="text-sm text-muted-foreground">ETA</p>
                <p class="font-medium">{{ formattedEta }}</p>
              </div>
            </div>
          </div>
          <div v-else-if="status?.error" class="flex items-center gap-2 text-red-500">
            <AlertCircle class="w-5 h-5" />
            {{ status.error }}
          </div>
          <div v-else class="text-muted-foreground text-center py-4">Training not running</div>
          <div v-if="trainingLog.length" class="mt-4">
            <h3 class="text-sm font-medium mb-2">Training Log</h3>
            <div class="h-48 overflow-auto bg-background rounded-lg p-3 font-mono text-xs">
              <div v-for="(line, i) in trainingLog.slice(-100)" :key="i" class="text-muted-foreground">{{ line }}</div>
            </div>
          </div>
        </div>
      </div>

      <!-- Adapters -->
      <div class="bg-card rounded-lg border border-border">
        <div class="p-4 border-b border-border flex items-center justify-between">
          <h2 class="text-lg font-semibold">LoRA Adapters</h2>
          <button class="p-2 rounded-lg bg-secondary hover:bg-secondary/80 transition-colors" @click="() => refetchAdapters()">
            <RefreshCw class="w-4 h-4" />
          </button>
        </div>
        <div v-if="!adapters.length" class="p-8 text-center text-muted-foreground">No adapters found</div>
        <div v-else class="divide-y divide-border">
          <div v-for="adapter in adapters" :key="adapter.name" class="flex items-center justify-between p-4">
            <div class="flex items-center gap-3">
              <CheckCircle2 v-if="adapter.active" class="w-5 h-5 text-green-500" />
              <div v-else class="w-5 h-5 rounded-full border-2 border-border" />
              <div>
                <p class="font-medium">{{ adapter.name }}</p>
                <p class="text-sm text-muted-foreground">{{ adapter.size_mb }} MB</p>
              </div>
            </div>
            <div class="flex items-center gap-2">
              <button
v-if="!adapter.active" :disabled="activateAdapterMutation.isPending.value" class="px-3 py-1.5 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 disabled:opacity-50 transition-colors text-sm"
                @click="activateAdapterMutation.mutate(adapter.name)">
                Activate
              </button>
              <button
v-if="!adapter.active" :disabled="deleteAdapterMutation.isPending.value" class="p-2 text-red-500 hover:bg-red-500/20 rounded-lg transition-colors"
                @click="deleteAdapterMutation.mutate(adapter.name)">
                <Trash2 class="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>
      </div>
      </template>

      <!-- ====== CLOUD AI MODE ====== -->
      <template v-if="llmMode === 'cloud' || authStore.isCloudMode">
        <!-- Wiki RAG Status -->
        <div class="bg-card rounded-lg border border-border">
          <div class="p-4 border-b border-border flex items-center justify-between">
            <div>
              <h2 class="text-lg font-semibold flex items-center gap-2">
                <BookOpenCheck class="w-5 h-5" />
                Wiki RAG — База знаний
              </h2>
              <p class="text-sm text-muted-foreground mt-1">
                Индексация документов для контекстных подсказок в промпте Cloud AI
              </p>
            </div>
            <button
              :disabled="reloadWikiMutation.isPending.value"
              class="flex items-center gap-2 px-3 py-1.5 bg-secondary rounded-lg hover:bg-secondary/80 disabled:opacity-50 transition-colors text-sm"
              @click="reloadWikiMutation.mutate()"
            >
              <RefreshCw :class="['w-4 h-4', reloadWikiMutation.isPending.value && 'animate-spin']" />
              Переиндексировать
            </button>
          </div>

          <div class="p-4">
            <!-- Stats -->
            <div v-if="wikiStats" class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
              <div class="p-3 bg-secondary rounded-lg">
                <p class="text-xs text-muted-foreground">Секций</p>
                <p class="text-xl font-bold">{{ wikiStats.sections_indexed }}</p>
              </div>
              <div class="p-3 bg-secondary rounded-lg">
                <p class="text-xs text-muted-foreground">Файлов</p>
                <p class="text-xl font-bold">{{ wikiStats.files_indexed }}</p>
              </div>
              <div class="p-3 bg-secondary rounded-lg">
                <p class="text-xs text-muted-foreground">Уникальных токенов</p>
                <p class="text-xl font-bold">{{ wikiStats.unique_tokens }}</p>
              </div>
              <div class="p-3 rounded-lg" :class="wikiStats.available ? 'bg-green-500/10 border border-green-500/20' : 'bg-red-500/10 border border-red-500/20'">
                <p class="text-xs text-muted-foreground">Статус</p>
                <p class="text-xl font-bold" :class="wikiStats.available ? 'text-green-500' : 'text-red-500'">
                  {{ wikiStats.available ? 'Активен' : 'Пуст' }}
                </p>
              </div>
            </div>

            <!-- Source files -->
            <div v-if="wikiSourceFiles.length" class="mt-2">
              <p class="text-sm font-medium mb-2">Проиндексированные файлы:</p>
              <div class="flex flex-wrap gap-1.5">
                <span
                  v-for="file in wikiSourceFiles"
                  :key="file"
                  class="px-2 py-0.5 bg-secondary text-xs rounded"
                >{{ file }}</span>
              </div>
            </div>
          </div>
        </div>

        <!-- Collections -->
        <div class="bg-card rounded-lg border border-border">
          <div class="p-4 border-b border-border flex items-center justify-between">
            <div>
              <h2 class="text-lg font-semibold flex items-center gap-2">
                <FolderClosed class="w-5 h-5" />
                Коллекции
              </h2>
              <p class="text-sm text-muted-foreground mt-1">
                Группы документов для раздельного поиска и индексации
              </p>
              <p v-if="projectKbMessage" class="text-sm mt-1" :class="projectKbMessage.ok ? 'text-green-500' : 'text-red-500'">
                {{ projectKbMessage.text }}
              </p>
            </div>
            <button
              :disabled="syncProjectKbMutation.isPending.value"
              title="Пересобрать вики и коллекцию «Секретарь24» из репозитория (само — каждые 15 минут)"
              class="flex items-center gap-2 px-3 py-2 bg-secondary rounded-lg text-sm hover:bg-secondary/80 disabled:opacity-50 transition-colors"
              @click="syncProjectKbMutation.mutate()">
              <Loader2 v-if="syncProjectKbMutation.isPending.value" class="w-4 h-4 animate-spin" />
              <Zap v-else class="w-4 h-4" />
              Обновить вики и код
            </button>
          </div>

          <div class="p-4">
            <div class="flex flex-wrap items-center gap-2">
              <!-- "All" pill -->
              <button
                class="px-3 py-1.5 rounded-full text-sm font-medium transition-colors"
                :class="selectedCollectionId === null ? 'bg-primary text-primary-foreground' : 'bg-secondary hover:bg-secondary/80'"
                @click="selectCollection(null)"
              >
                Все
              </button>

              <!-- Collection pills -->
              <button
                v-for="col in collections"
                :key="col.id"
                class="group px-3 py-1.5 rounded-full text-sm font-medium transition-colors flex items-center gap-1.5"
                :class="selectedCollectionId === col.id ? 'bg-primary text-primary-foreground' : 'bg-secondary hover:bg-secondary/80'"
                @click="selectCollection(col.id)"
              >
                <Lock v-if="col.owner_id !== null" class="w-3 h-3 opacity-70" :title="ownerLabel(col.owner_id)" />
                {{ col.name }}
                <span class="text-xs opacity-70">({{ col.document_count }})</span>
                <button
                  v-if="col.slug !== 'default' && canModifyCollection(col)"
                  class="ml-1 opacity-0 group-hover:opacity-100 hover:text-red-500 transition-opacity"
                  @click.stop="confirmDeleteCollection(col)"
                >
                  <X class="w-3 h-3" />
                </button>
              </button>

              <!-- Create button -->
              <button
                class="px-3 py-1.5 rounded-full text-sm font-medium bg-secondary hover:bg-secondary/80 transition-colors flex items-center gap-1"
                @click="showCreateCollectionDialog = true"
              >
                <Plus class="w-3.5 h-3.5" />
                Новая
              </button>
            </div>

            <!-- Create collection inline form -->
            <div v-if="showCreateCollectionDialog" class="mt-3 p-3 bg-secondary/50 rounded-lg border border-border">
              <div class="flex items-end gap-3">
                <div class="flex-1">
                  <label class="text-xs text-muted-foreground mb-1 block">Название</label>
                  <input
                    v-model="newCollectionName"
                    type="text"
                    placeholder="Напр. FAQ, Продукт, Поддержка..."
                    class="w-full px-3 py-1.5 bg-background rounded-lg text-sm border border-border"
                    @keydown.enter="submitCreateCollection"
                    @keydown.escape="showCreateCollectionDialog = false"
                  />
                </div>
                <div class="flex-1">
                  <label class="text-xs text-muted-foreground mb-1 block">Описание (необязательно)</label>
                  <input
                    v-model="newCollectionDescription"
                    type="text"
                    placeholder="Краткое описание..."
                    class="w-full px-3 py-1.5 bg-background rounded-lg text-sm border border-border"
                    @keydown.enter="submitCreateCollection"
                    @keydown.escape="showCreateCollectionDialog = false"
                  />
                </div>
                <button
                  :disabled="!newCollectionName.trim() || createCollectionMutation.isPending.value"
                  class="px-3 py-1.5 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 disabled:opacity-50 transition-colors text-sm flex items-center gap-1"
                  @click="submitCreateCollection"
                >
                  <Loader2 v-if="createCollectionMutation.isPending.value" class="w-3.5 h-3.5 animate-spin" />
                  Создать
                </button>
                <button
                  class="px-3 py-1.5 bg-secondary rounded-lg hover:bg-secondary/80 transition-colors text-sm"
                  @click="showCreateCollectionDialog = false"
                >
                  Отмена
                </button>
              </div>
              <div v-if="createCollectionMutation.error.value" class="mt-2 text-red-500 text-xs">
                {{ createCollectionMutation.error.value }}
              </div>
            </div>
          </div>
        </div>

        <!-- RSS Feeds -->
        <div class="bg-card rounded-lg border border-border">
          <div class="p-4 border-b border-border flex items-center justify-between flex-wrap gap-2">
            <div>
              <h2 class="text-lg font-semibold flex items-center gap-2">
                <Rss class="w-5 h-5" />
                {{ t('rss.title') }}
              </h2>
              <p class="text-sm text-muted-foreground mt-1">{{ t('rss.description') }}</p>
            </div>
            <div class="flex items-center gap-2">
              <button
                :disabled="syncAllRssMutation.isPending.value || rssFeeds.length === 0"
                class="flex items-center gap-2 px-3 py-1.5 bg-secondary hover:bg-secondary/80 rounded-lg transition-colors text-sm disabled:opacity-50"
                @click="syncAllRssMutation.mutate()"
              >
                <Loader2 v-if="syncAllRssMutation.isPending.value" class="w-4 h-4 animate-spin" />
                <RefreshCcw v-else class="w-4 h-4" />
                {{ t('rss.syncAll') }}
              </button>
              <button
                class="flex items-center gap-2 px-3 py-1.5 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 transition-colors text-sm"
                @click="showRssFeedForm = !showRssFeedForm"
              >
                <Plus class="w-4 h-4" />
                {{ t('rss.add') }}
              </button>
            </div>
          </div>

          <div class="p-4 space-y-3">
            <!-- Add feed form -->
            <div v-if="showRssFeedForm" class="p-3 bg-secondary/50 rounded-lg border border-border space-y-3">
              <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <label class="text-xs text-muted-foreground mb-1 block">{{ t('rss.name') }}</label>
                  <input
                    v-model="rssFeedFormData.name"
                    type="text"
                    :placeholder="t('rss.namePlaceholder')"
                    class="w-full px-3 py-1.5 bg-background rounded-lg text-sm border border-border"
                  />
                </div>
                <div>
                  <label class="text-xs text-muted-foreground mb-1 block">{{ t('rss.url') }}</label>
                  <input
                    v-model="rssFeedFormData.url"
                    type="text"
                    placeholder="https://example.com/rss.xml"
                    class="w-full px-3 py-1.5 bg-background rounded-lg text-sm border border-border"
                  />
                </div>
                <div>
                  <label class="text-xs text-muted-foreground mb-1 block">{{ t('rss.collection') }}</label>
                  <select
                    v-model="rssFeedFormData.collection_id"
                    class="w-full px-3 py-1.5 bg-background rounded-lg text-sm border border-border"
                  >
                    <option :value="0">{{ t('rss.collectionPlaceholder') }}</option>
                    <option v-for="c in collections" :key="c.id" :value="c.id">{{ c.name }}</option>
                  </select>
                </div>
                <div class="flex flex-wrap items-center gap-4 pt-5">
                  <label class="flex items-center gap-2 text-xs">
                    <input v-model="rssFeedFormData.fetch_full_text" type="checkbox" />
                    {{ t('rss.fetchFullText') }}
                  </label>
                  <label class="flex items-center gap-2 text-xs">
                    <input v-model="rssFeedFormData.verify_ssl" type="checkbox" />
                    {{ t('rss.verifySsl') }}
                  </label>
                </div>
              </div>
              <div class="flex justify-end gap-2">
                <button
                  class="px-3 py-1.5 bg-secondary rounded-lg hover:bg-secondary/80 transition-colors text-sm"
                  @click="showRssFeedForm = false"
                >
                  {{ t('common.cancel') }}
                </button>
                <button
                  :disabled="!rssFeedFormData.name.trim() || !rssFeedFormData.url.trim() || !rssFeedFormData.collection_id || createRssFeedMutation.isPending.value"
                  class="px-3 py-1.5 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 disabled:opacity-50 transition-colors text-sm flex items-center gap-1"
                  @click="submitCreateRssFeed"
                >
                  <Loader2 v-if="createRssFeedMutation.isPending.value" class="w-3.5 h-3.5 animate-spin" />
                  {{ t('common.create') }}
                </button>
              </div>
            </div>

            <div v-if="rssFeeds.length === 0" class="text-sm text-muted-foreground text-center py-6">
              {{ t('rss.empty') }}
            </div>

            <!-- Feed cards -->
            <div v-else class="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div
                v-for="feed in rssFeeds"
                :key="feed.id"
                class="p-3 bg-secondary/30 rounded-lg border border-border space-y-2"
              >
                <div class="flex items-start justify-between gap-2">
                  <div class="flex-1 min-w-0">
                    <div class="flex items-center gap-2 flex-wrap">
                      <span class="font-medium text-sm truncate">{{ feed.name }}</span>
                      <span
                        v-if="feed.sync_status === 'syncing'"
                        class="text-xs px-1.5 py-0.5 rounded bg-blue-500/15 text-blue-500"
                      >
                        {{ t('rss.statusSyncing') }}
                      </span>
                      <span
                        v-else-if="feed.sync_status === 'error'"
                        class="text-xs px-1.5 py-0.5 rounded bg-red-500/15 text-red-500"
                      >
                        {{ t('rss.statusError') }}
                      </span>
                      <span
                        v-else
                        class="text-xs px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-500"
                      >
                        {{ t('rss.statusIdle') }}
                      </span>
                    </div>
                    <a
                      :href="feed.url"
                      target="_blank"
                      rel="noopener"
                      class="text-xs text-muted-foreground hover:text-primary truncate block"
                    >{{ feed.url }}</a>
                  </div>
                  <div class="flex items-center gap-1 shrink-0">
                    <button
                      class="p-1 rounded hover:bg-secondary transition-colors"
                      :title="t('rss.sync')"
                      :disabled="syncRssFeedMutation.isPending.value"
                      @click="syncRssFeedMutation.mutate(feed.id)"
                    >
                      <Loader2
                        v-if="syncRssFeedMutation.isPending.value && syncRssFeedMutation.variables.value === feed.id"
                        class="w-4 h-4 animate-spin"
                      />
                      <RefreshCcw v-else class="w-4 h-4" />
                    </button>
                    <button
                      class="p-1 rounded hover:bg-red-500/10 hover:text-red-500 transition-colors"
                      :title="t('common.delete')"
                      @click="confirmDeleteRssFeed(feed)"
                    >
                      <Trash2 class="w-4 h-4" />
                    </button>
                  </div>
                </div>
                <div class="flex items-center gap-3 text-xs text-muted-foreground flex-wrap">
                  <span class="flex items-center gap-1">
                    <FolderClosed class="w-3 h-3" />
                    {{ feed.collection_id ? collectionNameById[feed.collection_id] || `#${feed.collection_id}` : '—' }}
                  </span>
                  <span>{{ t('rss.itemsCount', { n: feed.item_count }) }}</span>
                  <span v-if="feed.last_synced">{{ t('rss.lastSync') }}: {{ new Date(feed.last_synced).toLocaleString() }}</span>
                  <span v-else>{{ t('rss.neverSynced') }}</span>
                  <label class="flex items-center gap-1 cursor-pointer">
                    <input
                      type="checkbox"
                      :checked="feed.enabled"
                      @change="toggleRssFeedMutation.mutate({ id: feed.id, enabled: ($event.target as HTMLInputElement).checked })"
                    />
                    {{ t('rss.enabled') }}
                  </label>
                </div>
                <div v-if="feed.last_error" class="text-xs text-red-500 truncate" :title="feed.last_error">
                  {{ feed.last_error }}
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- Site knowledge feeds -->
        <div class="bg-card rounded-lg border border-border">
          <div class="p-4 border-b border-border flex items-center justify-between flex-wrap gap-2">
            <div>
              <h2 class="text-lg font-semibold flex items-center gap-2">
                <Globe class="w-5 h-5" />
                {{ t('siteFeeds.title') }}
              </h2>
              <p class="text-sm text-muted-foreground mt-1">{{ t('siteFeeds.description') }}</p>
            </div>
            <button
              class="flex items-center gap-2 px-3 py-1.5 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 transition-colors text-sm"
              @click="showSiteFeedForm = !showSiteFeedForm"
            >
              <Plus class="w-4 h-4" />
              {{ t('siteFeeds.add') }}
            </button>
          </div>

          <div class="p-4 space-y-3">
            <div v-if="showSiteFeedForm" class="p-3 bg-secondary/50 rounded-lg border border-border space-y-3">
              <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <label class="text-xs text-muted-foreground mb-1 block">{{ t('siteFeeds.name') }}</label>
                  <input
                    v-model="siteFeedFormData.name"
                    type="text"
                    :placeholder="t('siteFeeds.namePlaceholder')"
                    class="w-full px-3 py-1.5 bg-background rounded-lg text-sm border border-border"
                  />
                </div>
                <div>
                  <label class="text-xs text-muted-foreground mb-1 block">{{ t('siteFeeds.url') }}</label>
                  <input
                    v-model="siteFeedFormData.url"
                    type="text"
                    placeholder="https://example.com/api/knowledge-feed/public"
                    class="w-full px-3 py-1.5 bg-background rounded-lg text-sm border border-border"
                  />
                </div>
                <div>
                  <label class="text-xs text-muted-foreground mb-1 block">{{ t('siteFeeds.token') }}</label>
                  <input
                    v-model="siteFeedFormData.token"
                    type="password"
                    autocomplete="off"
                    class="w-full px-3 py-1.5 bg-background rounded-lg text-sm border border-border"
                  />
                </div>
                <div>
                  <label class="text-xs text-muted-foreground mb-1 block">{{ t('siteFeeds.collection') }}</label>
                  <select
                    v-model="siteFeedFormData.collection_id"
                    class="w-full px-3 py-1.5 bg-background rounded-lg text-sm border border-border"
                  >
                    <option :value="0">{{ t('siteFeeds.collectionPlaceholder') }}</option>
                    <option v-for="c in collections" :key="c.id" :value="c.id">{{ c.name }}</option>
                  </select>
                </div>
              </div>
              <div class="flex justify-end gap-2">
                <button
                  class="px-3 py-1.5 bg-secondary rounded-lg hover:bg-secondary/80 transition-colors text-sm"
                  @click="showSiteFeedForm = false"
                >
                  {{ t('common.cancel') }}
                </button>
                <button
                  :disabled="!siteFeedFormData.name.trim() || !siteFeedFormData.url.trim() || !siteFeedFormData.collection_id || createSiteFeedMutation.isPending.value"
                  class="px-3 py-1.5 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 disabled:opacity-50 transition-colors text-sm flex items-center gap-1"
                  @click="submitCreateSiteFeed"
                >
                  <Loader2 v-if="createSiteFeedMutation.isPending.value" class="w-3.5 h-3.5 animate-spin" />
                  {{ t('common.create') }}
                </button>
              </div>
            </div>

            <div v-if="siteFeeds.length === 0" class="text-sm text-muted-foreground text-center py-6">
              {{ t('siteFeeds.empty') }}
            </div>

            <div v-else class="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div
                v-for="feed in siteFeeds"
                :key="feed.id"
                class="p-3 bg-secondary/30 rounded-lg border border-border space-y-2"
              >
                <div class="flex items-start justify-between gap-2">
                  <div class="flex-1 min-w-0">
                    <div class="flex items-center gap-2 flex-wrap">
                      <span class="font-medium text-sm truncate">{{ feed.name }}</span>
                      <span
                        v-if="feed.sync_status === 'syncing'"
                        class="text-xs px-1.5 py-0.5 rounded bg-blue-500/15 text-blue-500"
                      >{{ t('siteFeeds.statusSyncing') }}</span>
                      <span
                        v-else-if="feed.sync_status === 'error'"
                        class="text-xs px-1.5 py-0.5 rounded bg-red-500/15 text-red-500"
                      >{{ t('siteFeeds.statusError') }}</span>
                      <span
                        v-else
                        class="text-xs px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-500"
                      >{{ t('siteFeeds.statusIdle') }}</span>
                    </div>
                    <div class="text-xs text-muted-foreground truncate">{{ feed.url }}</div>
                  </div>
                  <div class="flex items-center gap-1 shrink-0">
                    <button
                      class="p-1 rounded hover:bg-secondary transition-colors"
                      :title="t('siteFeeds.sync')"
                      :disabled="syncSiteFeedMutation.isPending.value"
                      @click="syncSiteFeedMutation.mutate(feed.id)"
                    >
                      <Loader2
                        v-if="syncSiteFeedMutation.isPending.value && syncSiteFeedMutation.variables.value === feed.id"
                        class="w-4 h-4 animate-spin"
                      />
                      <RefreshCcw v-else class="w-4 h-4" />
                    </button>
                    <button
                      class="p-1 rounded hover:bg-red-500/10 hover:text-red-500 transition-colors"
                      :title="t('common.delete')"
                      @click="confirmDeleteSiteFeed(feed)"
                    >
                      <Trash2 class="w-4 h-4" />
                    </button>
                  </div>
                </div>
                <div class="flex items-center gap-3 text-xs text-muted-foreground flex-wrap">
                  <span class="flex items-center gap-1">
                    <FolderClosed class="w-3 h-3" />
                    {{ feed.collection_id ? collectionNameById[feed.collection_id] || `#${feed.collection_id}` : '—' }}
                  </span>
                  <span>{{ t('siteFeeds.docsCount', { n: feed.document_count }) }}</span>
                  <span v-if="feed.has_token" class="flex items-center gap-1">
                    <KeyRound class="w-3 h-3" />
                    {{ t('siteFeeds.tokenSet') }}
                  </span>
                  <span v-if="feed.last_synced">{{ t('siteFeeds.lastSync') }}: {{ new Date(feed.last_synced + 'Z').toLocaleString() }}</span>
                  <span v-else>{{ t('siteFeeds.neverSynced') }}</span>
                  <label class="flex items-center gap-1 cursor-pointer">
                    <input
                      type="checkbox"
                      :checked="feed.enabled"
                      @change="toggleSiteFeedMutation.mutate({ id: feed.id, enabled: ($event.target as HTMLInputElement).checked })"
                    />
                    {{ t('siteFeeds.enabled') }}
                  </label>
                </div>
                <div v-if="feed.last_error" class="text-xs text-red-500 truncate" :title="feed.last_error">
                  {{ feed.last_error }}
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- GitHub Repositories -->
        <div class="bg-card rounded-lg border border-border">
          <div class="p-4 border-b border-border flex items-center justify-between">
            <div>
              <h2 class="text-lg font-semibold flex items-center gap-2">
                <Github class="w-5 h-5" />
                {{ t('githubRepos.title') }}
              </h2>
              <p class="text-sm text-muted-foreground mt-1">{{ t('githubRepos.description') }}</p>
            </div>
            <button
              class="flex items-center gap-2 px-3 py-1.5 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 transition-colors text-sm"
              @click="showGitHubRepoForm = !showGitHubRepoForm"
            >
              <Plus class="w-4 h-4" />
              {{ t('githubRepos.connectRepo') }}
            </button>
          </div>

          <div class="p-4 space-y-4">
            <!-- Connect form -->
            <div v-if="showGitHubRepoForm" class="p-4 bg-secondary/50 rounded-lg border border-border space-y-3">
              <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <label class="text-xs text-muted-foreground mb-1 block">{{ t('githubRepos.name') }}</label>
                  <input
                    v-model="gitHubRepoFormData.name"
                    type="text"
                    :placeholder="t('githubRepos.namePlaceholder')"
                    class="w-full px-3 py-1.5 bg-background rounded-lg text-sm border border-border"
                  />
                </div>
                <div>
                  <label class="text-xs text-muted-foreground mb-1 block">{{ t('githubRepos.branch') }}</label>
                  <input
                    v-model="gitHubRepoFormData.branch"
                    type="text"
                    placeholder="main"
                    class="w-full px-3 py-1.5 bg-background rounded-lg text-sm border border-border"
                  />
                </div>
                <div>
                  <label class="text-xs text-muted-foreground mb-1 block">GitHub Owner</label>
                  <input
                    v-model="gitHubRepoFormData.github_owner"
                    type="text"
                    placeholder="owner"
                    class="w-full px-3 py-1.5 bg-background rounded-lg text-sm border border-border"
                  />
                </div>
                <div>
                  <label class="text-xs text-muted-foreground mb-1 block">GitHub Repo</label>
                  <input
                    v-model="gitHubRepoFormData.github_repo"
                    type="text"
                    placeholder="repo"
                    class="w-full px-3 py-1.5 bg-background rounded-lg text-sm border border-border"
                  />
                </div>
                <div class="md:col-span-2">
                  <label class="text-xs text-muted-foreground mb-1 block">{{ t('githubRepos.token') }}</label>
                  <input
                    v-model="gitHubRepoFormData.github_token"
                    type="password"
                    :placeholder="t('githubRepos.tokenPlaceholder')"
                    class="w-full px-3 py-1.5 bg-background rounded-lg text-sm border border-border"
                  />
                  <p class="text-xs text-muted-foreground mt-1">{{ t('githubRepos.tokenHint') }}</p>
                </div>
              </div>
              <div class="flex items-center gap-2">
                <button
                  :disabled="!gitHubRepoFormData.name.trim() || !gitHubRepoFormData.github_owner.trim() || !gitHubRepoFormData.github_repo.trim() || connectGitHubRepoMutation.isPending.value"
                  class="flex items-center gap-2 px-3 py-1.5 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 disabled:opacity-50 transition-colors text-sm"
                  @click="submitConnectGitHubRepo"
                >
                  <Loader2 v-if="connectGitHubRepoMutation.isPending.value" class="w-3.5 h-3.5 animate-spin" />
                  {{ connectGitHubRepoMutation.isPending.value ? t('githubRepos.connecting') : t('githubRepos.connectRepo') }}
                </button>
                <button
                  class="px-3 py-1.5 bg-secondary rounded-lg hover:bg-secondary/80 transition-colors text-sm"
                  @click="showGitHubRepoForm = false"
                >
                  {{ t('common.cancel') }}
                </button>
              </div>
              <div v-if="connectGitHubRepoMutation.error.value" class="flex items-center gap-2 p-3 bg-red-500/10 border border-red-500/20 rounded-lg text-red-500 text-sm">
                <AlertCircle class="w-4 h-4 flex-shrink-0" />
                {{ connectGitHubRepoMutation.error.value }}
              </div>
            </div>

            <!-- Connected repos table -->
            <div v-if="gitHubRepos.length" class="overflow-x-auto">
              <table class="w-full text-sm">
                <thead>
                  <tr class="border-b border-border">
                    <th class="text-left p-2 font-medium text-muted-foreground">{{ t('githubRepos.name') }}</th>
                    <th class="text-left p-2 font-medium text-muted-foreground">{{ t('githubRepos.repository') }}</th>
                    <th class="text-left p-2 font-medium text-muted-foreground">{{ t('githubRepos.status') }}</th>
                    <th class="text-right p-2 font-medium text-muted-foreground">{{ t('githubRepos.files') }}</th>
                    <th class="text-right p-2 font-medium text-muted-foreground">{{ t('githubRepos.lastSynced') }}</th>
                    <th class="text-right p-2 font-medium text-muted-foreground">{{ t('githubRepos.actions') }}</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="repo in gitHubRepos" :key="repo.id" class="border-b border-border/50 hover:bg-secondary/50">
                    <td class="p-2 font-medium">{{ repo.name }}</td>
                    <td class="p-2 text-muted-foreground font-mono text-xs">{{ repo.github_owner }}/{{ repo.github_repo }}</td>
                    <td class="p-2">
                      <span
                        class="px-1.5 py-0.5 text-xs rounded"
                        :class="{
                          'bg-green-500/10 text-green-500': repo.sync_status === 'idle',
                          'bg-blue-500/10 text-blue-500': repo.sync_status === 'syncing',
                          'bg-red-500/10 text-red-500': repo.sync_status === 'error',
                        }"
                      >
                        {{ repo.sync_status === 'idle' ? t('githubRepos.statusIdle') : repo.sync_status === 'syncing' ? t('githubRepos.statusSyncing') : t('githubRepos.statusError') }}
                      </span>
                    </td>
                    <td class="p-2 text-right">{{ repo.file_count }}</td>
                    <td class="p-2 text-right text-muted-foreground text-xs">{{ repo.last_synced || '—' }}</td>
                    <td class="p-2 text-right">
                      <div class="flex items-center justify-end gap-1">
                        <button
                          :disabled="syncGitHubRepoMutation.isPending.value"
                          class="p-1.5 hover:bg-secondary rounded-lg transition-colors"
                          :title="t('githubRepos.sync')"
                          @click="syncGitHubRepoMutation.mutate(repo.id)"
                        >
                          <RefreshCw :class="['w-4 h-4', syncGitHubRepoMutation.isPending.value && syncGitHubRepoMutation.variables.value === repo.id && 'animate-spin']" />
                        </button>
                        <button
                          :disabled="deleteGitHubRepoMutation.isPending.value"
                          class="p-1.5 text-red-500 hover:bg-red-500/20 rounded-lg transition-colors"
                          :title="t('githubRepos.delete')"
                          @click="confirmDeleteGitHubRepo(repo)"
                        >
                          <Trash2 class="w-4 h-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div v-else-if="!showGitHubRepoForm" class="text-center p-6 text-muted-foreground text-sm">
              {{ t('githubRepos.noProjects') }}
            </div>
          </div>
        </div>

        <!-- Knowledge Base Documents -->
        <div class="bg-card rounded-lg border border-border">
          <div class="p-4 border-b border-border">
            <h2 class="text-lg font-semibold flex items-center gap-2">
              <FileUp class="w-5 h-5" />
              Документы базы знаний
              <span v-if="selectedCollectionId !== null" class="text-sm font-normal text-muted-foreground">
                — {{ collections.find(c => c.id === selectedCollectionId)?.name }}
              </span>
            </h2>
            <div v-if="selectedCollection" class="mt-2 flex items-center gap-2 text-sm">
              <Lock v-if="selectedCollection.owner_id !== null" class="w-3.5 h-3.5 text-muted-foreground" />
              <span class="text-muted-foreground">Доступ:</span>
              <select
                v-if="isWikiManager"
                :value="selectedCollection.owner_id ?? ''"
                :disabled="setCollectionOwnerMutation.isPending.value"
                class="px-2 py-1 bg-background rounded-lg text-sm border border-border"
                @change="onCollectionOwnerChange(selectedCollection.id, $event)"
              >
                <option value="">Общая — видят все пользователи</option>
                <option v-for="u in ownerCandidates?.users || []" :key="u.id" :value="u.id">
                  Личная — {{ u.display_name || u.username }}
                </option>
              </select>
              <span v-else>{{ ownerLabel(selectedCollection.owner_id) }}</span>
            </div>
            <p class="text-sm text-muted-foreground mt-1">
              Загрузка .md / .txt файлов в wiki-pages/ для индексации
            </p>
          </div>

          <div class="p-4 space-y-4">
            <!-- Upload -->
            <div class="flex items-center gap-3">
              <input
                id="knowledge-doc-upload"
                type="file"
                accept=".md,.txt"
                class="hidden"
                @change="handleKnowledgeDocSelect"
              />
              <label
                for="knowledge-doc-upload"
                class="inline-flex items-center gap-2 px-4 py-2 bg-secondary rounded-lg cursor-pointer hover:bg-secondary/80 transition-colors text-sm"
              >
                <Upload class="w-4 h-4" />
                Выбрать файл
              </label>
              <template v-if="uploadingKnowledgeDoc">
                <span class="text-sm">{{ uploadingKnowledgeDoc.name }} ({{ formatFileSize(uploadingKnowledgeDoc.size) }})</span>
                <button
                  :disabled="uploadDocMutation.isPending.value"
                  class="px-3 py-1.5 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 disabled:opacity-50 transition-colors text-sm"
                  @click="uploadKnowledgeDoc"
                >
                  <Loader2 v-if="uploadDocMutation.isPending.value" class="w-4 h-4 animate-spin inline mr-1" />
                  Загрузить
                </button>
              </template>
            </div>

            <!-- Error -->
            <div v-if="uploadDocMutation.error.value" class="flex items-center gap-2 p-3 bg-red-500/10 border border-red-500/20 rounded-lg text-red-500 text-sm">
              <AlertCircle class="w-4 h-4 flex-shrink-0" />
              {{ uploadDocMutation.error.value }}
            </div>

            <!-- Documents table -->
            <div v-if="wikiDocuments.length" class="overflow-x-auto">
              <table class="w-full text-sm">
                <thead>
                  <tr class="border-b border-border">
                    <th class="text-left p-2 font-medium text-muted-foreground">Файл</th>
                    <th class="text-left p-2 font-medium text-muted-foreground">Название</th>
                    <th class="text-left p-2 font-medium text-muted-foreground">Тип</th>
                    <th class="text-right p-2 font-medium text-muted-foreground">Секций</th>
                    <th class="text-right p-2 font-medium text-muted-foreground">Размер</th>
                    <th class="text-right p-2 font-medium text-muted-foreground"></th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="doc in wikiDocuments" :key="doc.id" class="border-b border-border/50 hover:bg-secondary/50">
                    <td class="p-2 font-mono text-xs">{{ doc.filename }}</td>
                    <td class="p-2">{{ doc.title }}</td>
                    <td class="p-2">
                      <span class="px-1.5 py-0.5 bg-secondary text-xs rounded">{{ doc.source_type }}</span>
                    </td>
                    <td class="p-2 text-right">{{ doc.section_count }}</td>
                    <td class="p-2 text-right text-muted-foreground">{{ formatFileSize(doc.file_size_bytes) }}</td>
                    <td class="p-2 text-right">
                      <button
                        :disabled="deleteDocMutation.isPending.value"
                        class="p-1.5 text-red-500 hover:bg-red-500/20 rounded-lg transition-colors"
                        @click="deleteDocMutation.mutate(doc.id)"
                      >
                        <Trash2 class="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div v-else class="text-center p-6 text-muted-foreground text-sm">
              Документы не загружены. Существующие wiki-pages/ файлы будут синхронизированы автоматически.
            </div>
          </div>
        </div>

        <!-- Test Search -->
        <div class="bg-card rounded-lg border border-border">
          <div class="p-4 border-b border-border">
            <h2 class="text-lg font-semibold flex items-center gap-2">
              <Search class="w-5 h-5" />
              Тест поиска
            </h2>
            <p class="text-sm text-muted-foreground mt-1">
              Проверка релевантности результатов TF-IDF поиска по базе знаний
            </p>
          </div>

          <div class="p-4 space-y-4">
            <div class="flex items-center gap-3">
              <input
                v-model="searchQuery"
                type="text"
                placeholder="Введите поисковый запрос..."
                class="flex-1 px-3 py-2 bg-secondary rounded-lg text-sm"
                @keydown.enter="runWikiSearch"
              />
              <select
                v-model="searchTopK"
                class="px-3 py-2 bg-secondary rounded-lg text-sm"
              >
                <option :value="3">Top 3</option>
                <option :value="5">Top 5</option>
                <option :value="10">Top 10</option>
              </select>
              <button
                :disabled="searchWikiMutation.isPending.value || !searchQuery.trim()"
                class="flex items-center gap-2 px-4 py-2 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 disabled:opacity-50 transition-colors text-sm"
                @click="runWikiSearch"
              >
                <Loader2 v-if="searchWikiMutation.isPending.value" class="w-4 h-4 animate-spin" />
                <Search v-else class="w-4 h-4" />
                Поиск
              </button>
            </div>

            <!-- Results -->
            <div v-if="searchResults.length" class="space-y-3">
              <div
                v-for="(result, idx) in searchResults"
                :key="idx"
                class="p-4 bg-secondary/50 rounded-lg border border-border"
              >
                <div class="flex items-center justify-between mb-2">
                  <h4 class="font-medium text-sm">{{ result.title }}</h4>
                  <div class="flex items-center gap-2">
                    <span class="text-xs text-muted-foreground">{{ result.source_file }}</span>
                    <span class="px-2 py-0.5 bg-primary/20 text-primary text-xs font-mono rounded">{{ result.score }}</span>
                  </div>
                </div>
                <p class="text-sm text-muted-foreground whitespace-pre-line line-clamp-4">{{ result.body }}</p>
              </div>
            </div>
            <div v-else-if="searchWikiMutation.isSuccess.value && !searchResults.length" class="text-center p-4 text-muted-foreground text-sm">
              Ничего не найдено по запросу «{{ searchQuery }}»
            </div>
          </div>
        </div>
      </template>
    </template>

    <!-- ============== TTS TAB ============== -->
    <template v-if="activeTab === 'tts'">
      <!-- Voice Samples Section -->
      <div class="bg-card rounded-lg border border-border">
        <div class="p-4 border-b border-border">
          <h2 class="text-lg font-semibold flex items-center gap-2">
            <Mic class="w-5 h-5" />
            Voice Samples
          </h2>
        </div>

        <div class="p-4 space-y-4">
          <!-- Upload -->
          <div class="border-2 border-dashed border-border rounded-lg p-6 text-center">
            <Upload class="w-8 h-8 mx-auto text-muted-foreground mb-2" />
            <p class="text-sm text-muted-foreground mb-4">Upload WAV files with your voice</p>
            <input id="voice-upload" type="file" accept=".wav,.mp3,.ogg" multiple class="hidden" @change="handleVoiceSampleSelect" />
            <label for="voice-upload" class="inline-block px-4 py-2 bg-secondary rounded-lg cursor-pointer hover:bg-secondary/80 transition-colors">
              Select Files
            </label>
            <div v-if="uploadingVoiceSamples.length" class="mt-4">
              <p class="text-sm">{{ uploadingVoiceSamples.length }} files selected</p>
              <button
:disabled="uploadTtsSampleMutation.isPending.value" class="mt-2 px-4 py-2 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 disabled:opacity-50 transition-colors"
                @click="uploadVoiceSamples">
                <Loader2 v-if="uploadTtsSampleMutation.isPending.value" class="w-4 h-4 animate-spin inline mr-2" />
                Upload All
              </button>
            </div>
          </div>

          <!-- Samples Stats -->
          <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div class="p-4 bg-secondary rounded-lg">
              <p class="text-sm text-muted-foreground">Total Samples</p>
              <p class="text-2xl font-bold">{{ ttsSamples.length }}</p>
            </div>
            <div class="p-4 bg-secondary rounded-lg">
              <p class="text-sm text-muted-foreground">Transcribed</p>
              <p class="text-2xl font-bold text-green-500">{{ samplesWithTranscript.length }}</p>
            </div>
            <div class="p-4 bg-secondary rounded-lg">
              <p class="text-sm text-muted-foreground">Pending</p>
              <p class="text-2xl font-bold text-orange-500">{{ samplesWithoutTranscript.length }}</p>
            </div>
          </div>

          <!-- Samples List -->
          <div v-if="ttsSamples.length" class="space-y-2">
            <div class="flex items-center justify-between">
              <h3 class="text-sm font-medium">Voice Samples</h3>
              <button class="p-1.5 rounded-lg hover:bg-secondary transition-colors" @click="() => refetchTtsSamples()">
                <RefreshCw class="w-4 h-4" />
              </button>
            </div>
            <div class="border border-border rounded-lg divide-y divide-border max-h-96 overflow-auto">
              <div v-for="sample in ttsSamples" :key="sample.filename" class="p-3">
                <div class="flex items-center justify-between">
                  <div class="flex items-center gap-3 flex-1 min-w-0">
                    <AudioWaveform class="w-5 h-5 text-muted-foreground flex-shrink-0" />
                    <div class="min-w-0">
                      <p class="font-medium text-sm truncate">{{ sample.filename }}</p>
                      <p class="text-xs text-muted-foreground">
                        {{ formatDuration(sample.duration_sec) }} | {{ sample.size_kb.toFixed(1) }} KB
                        <span v-if="sample.transcript_edited" class="text-green-500 ml-2">edited</span>
                      </p>
                    </div>
                  </div>
                  <div class="flex items-center gap-2 flex-shrink-0">
                    <button class="p-1.5 hover:bg-secondary rounded-lg transition-colors" @click="startEditTranscript(sample)">
                      <Edit3 class="w-4 h-4" />
                    </button>
                    <button
:disabled="deleteTtsSampleMutation.isPending.value" class="p-1.5 text-red-500 hover:bg-red-500/20 rounded-lg transition-colors"
                      @click="deleteTtsSampleMutation.mutate(sample.filename)">
                      <Trash2 class="w-4 h-4" />
                    </button>
                  </div>
                </div>

                <!-- Transcript Editor -->
                <div v-if="editingSample === sample.filename" class="mt-3 space-y-2">
                  <textarea
v-model="editingTranscript" rows="3" class="w-full px-3 py-2 bg-secondary rounded-lg text-sm"
                    placeholder="Enter transcript..." />
                  <div class="flex gap-2">
                    <button
:disabled="updateTranscriptMutation.isPending.value" class="flex items-center gap-1 px-3 py-1.5 bg-green-600 text-white rounded-lg hover:bg-green-700 disabled:opacity-50 text-sm"
                      @click="saveTranscript">
                      <Save class="w-3 h-3" />
                      Save
                    </button>
                    <button
class="flex items-center gap-1 px-3 py-1.5 bg-secondary rounded-lg hover:bg-secondary/80 text-sm"
                      @click="cancelEditTranscript">
                      <X class="w-3 h-3" />
                      Cancel
                    </button>
                  </div>
                </div>

                <!-- Show transcript if not editing -->
                <div v-else-if="sample.transcript" class="mt-2 px-3 py-2 bg-secondary/50 rounded-lg text-sm text-muted-foreground">
                  {{ sample.transcript }}
                </div>
              </div>
            </div>
          </div>

          <!-- Transcription Button -->
          <div class="flex gap-2">
            <button
:disabled="transcribeMutation.isPending.value || ttsProcessing?.is_running || !samplesWithoutTranscript.length" class="flex items-center gap-2 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 transition-colors"
              @click="transcribeMutation.mutate()">
              <Loader2 v-if="transcribeMutation.isPending.value || (ttsProcessing?.is_running && ttsProcessing?.stage === 'transcribing')" class="w-4 h-4 animate-spin" />
              <Mic v-else class="w-4 h-4" />
              Transcribe with Whisper ({{ samplesWithoutTranscript.length }})
            </button>
          </div>

          <!-- Processing Status -->
          <div v-if="ttsProcessing?.is_running" class="border border-primary/50 bg-primary/5 rounded-lg p-4 space-y-3">
            <div class="flex items-center gap-2">
              <Loader2 class="w-4 h-4 animate-spin text-primary" />
              <span class="text-sm font-medium">{{ ttsProcessing.message || ttsProcessing.stage }}</span>
            </div>
            <div v-if="ttsProcessing.total > 0" class="h-2 bg-secondary rounded-full overflow-hidden">
              <div class="h-full bg-primary transition-all" :style="{ width: `${ttsProgressPercent}%` }" />
            </div>
          </div>
        </div>
      </div>

      <!-- Dataset Preparation -->
      <div class="bg-card rounded-lg border border-border">
        <div class="p-4 border-b border-border">
          <h2 class="text-lg font-semibold flex items-center gap-2">
            <Database class="w-5 h-5" />
            Dataset Preparation
          </h2>
        </div>

        <div class="p-4 space-y-4">
          <p class="text-sm text-muted-foreground">
            Prepare dataset for training by extracting audio codes from transcribed samples.
            Requires at least one sample with transcript.
          </p>

          <button
:disabled="prepareTtsDatasetMutation.isPending.value || ttsProcessing?.is_running || !samplesWithTranscript.length"
            class="flex items-center gap-2 px-4 py-2 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 disabled:opacity-50 transition-colors"
            @click="prepareTtsDatasetMutation.mutate()">
            <Loader2 v-if="prepareTtsDatasetMutation.isPending.value || (ttsProcessing?.is_running && ttsProcessing?.stage === 'preparing')" class="w-4 h-4 animate-spin" />
            <FileJson v-else class="w-4 h-4" />
            Prepare Dataset ({{ samplesWithTranscript.length }} samples)
          </button>
        </div>
      </div>

      <!-- TTS Training -->
      <div class="bg-card rounded-lg border border-border">
        <div class="p-4 border-b border-border flex items-center justify-between">
          <h2 class="text-lg font-semibold flex items-center gap-2">
            <Sparkles class="w-5 h-5" />
            Training (Qwen3-TTS)
          </h2>
          <div class="flex gap-2">
            <button
v-if="!ttsTraining?.is_running" :disabled="startTtsTrainingMutation.isPending.value" class="flex items-center gap-2 px-4 py-2 bg-green-600 text-white rounded-lg hover:bg-green-700 disabled:opacity-50 transition-colors"
              @click="startTtsTrainingMutation.mutate()">
              <PlayCircle class="w-4 h-4" />
              Start Training
            </button>
            <button
v-else :disabled="stopTtsTrainingMutation.isPending.value" class="flex items-center gap-2 px-4 py-2 bg-red-600 text-white rounded-lg hover:bg-red-700 disabled:opacity-50 transition-colors"
              @click="stopTtsTrainingMutation.mutate()">
              <StopCircle class="w-4 h-4" />
              Stop
            </button>
          </div>
        </div>

        <div class="p-4">
          <div v-if="ttsTraining?.is_running" class="space-y-4">
            <div>
              <div class="flex justify-between text-sm mb-1">
                <span>Epoch {{ ttsTraining.current_epoch }} / {{ ttsTraining.total_epochs }}</span>
                <span>Step {{ ttsTraining.current_step }}</span>
              </div>
              <div class="h-2 bg-secondary rounded-full overflow-hidden">
                <div class="h-full bg-primary transition-all" :style="{ width: `${ttsTrainingProgressPercent}%` }" />
              </div>
            </div>
            <div class="grid grid-cols-2 gap-4">
              <div>
                <p class="text-sm text-muted-foreground">Loss</p>
                <p class="font-medium">{{ ttsTraining.loss?.toFixed(4) }}</p>
              </div>
              <div>
                <p class="text-sm text-muted-foreground">Elapsed</p>
                <p class="font-medium">{{ Math.floor(ttsTraining.elapsed_seconds / 60) }}m</p>
              </div>
            </div>
          </div>
          <div v-else-if="ttsTraining?.error" class="flex items-center gap-2 text-red-500">
            <AlertCircle class="w-5 h-5" />
            {{ ttsTraining.error }}
          </div>
          <div v-else class="text-muted-foreground text-center py-4">Training not running</div>
        </div>
      </div>

      <!-- Trained TTS Models -->
      <div class="bg-card rounded-lg border border-border">
        <div class="p-4 border-b border-border flex items-center justify-between">
          <h2 class="text-lg font-semibold">Trained TTS Models</h2>
          <button class="p-2 rounded-lg bg-secondary hover:bg-secondary/80 transition-colors" @click="() => refetchTtsModels()">
            <RefreshCw class="w-4 h-4" />
          </button>
        </div>
        <div v-if="!ttsModels.length" class="p-8 text-center text-muted-foreground">No trained models yet</div>
        <div v-else class="divide-y divide-border">
          <div v-for="model in ttsModels" :key="model.name" class="flex items-center justify-between p-4">
            <div>
              <p class="font-medium">{{ model.name }}</p>
              <p class="text-sm text-muted-foreground">{{ model.epochs }} epochs | {{ model.modified }}</p>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

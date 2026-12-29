package org.voxquieta.app.presentation.screens

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.FavoriteBorder
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.Language
import androidx.compose.material.icons.filled.LocationOn
import androidx.compose.material.icons.filled.Menu
import androidx.compose.material.icons.automirrored.filled.MenuBook
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.WifiOff
import androidx.compose.material3.Badge
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.DrawerValue
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalDrawerSheet
import androidx.compose.material3.ModalNavigationDrawer
import androidx.compose.material3.NavigationDrawerItem
import androidx.compose.material3.NavigationDrawerItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Snackbar
import androidx.compose.material3.SnackbarDuration
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.rememberDrawerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.layout.boundsInWindow
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import org.voxquieta.app.R
import org.voxquieta.app.domain.models.Message
import org.voxquieta.app.presentation.components.ChatInputField
import org.voxquieta.app.presentation.components.ChatMessageItem
import org.voxquieta.app.presentation.components.ChatViewportBounds
import org.voxquieta.app.presentation.components.CrisisResourcesCard
import org.voxquieta.app.presentation.components.LocalChatViewportBounds
import org.voxquieta.app.presentation.components.ChurchFinderBanner
import org.voxquieta.app.presentation.components.LanguageSwitchBanner
import org.voxquieta.app.presentation.components.ChurchFinderBottomSheet
import org.voxquieta.app.presentation.components.FeatureSpotlight
import org.voxquieta.app.presentation.components.FollowUpChips
import org.voxquieta.app.presentation.components.LanguagePickerBottomSheet
import org.voxquieta.app.presentation.components.SessionLimitActions
import org.voxquieta.app.presentation.components.SpotlightTarget
import org.voxquieta.app.presentation.components.TranslationPickerBottomSheet
import org.voxquieta.app.presentation.components.VersesPanel
import org.voxquieta.app.presentation.components.WelcomeBanner
import org.voxquieta.app.presentation.components.buildVerseRefRegex
import org.voxquieta.app.presentation.components.cjkBookNamesFrom
import org.voxquieta.app.presentation.viewmodels.ChatViewModel
import org.voxquieta.app.presentation.viewmodels.ConversationsViewModel
import org.voxquieta.app.utils.DonateRef
import org.voxquieta.app.utils.LOCALIZED_BOOK_TO_ENGLISH
import org.voxquieta.app.utils.donateUrl
import org.voxquieta.app.hasTourBeenSeen
import org.voxquieta.app.markTourSeen
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ChatScreen(
    conversationId: String? = null,
    onOpenSettings: () -> Unit = {},
    onOpenAllConversations: () -> Unit = {},
    onSelectConversation: (String) -> Unit = {},
    onNewConversation: () -> Unit = {},
    viewModel: ChatViewModel = hiltViewModel(),
    conversationsViewModel: ConversationsViewModel = hiltViewModel(),
) {
    val uiState by viewModel.uiState.collectAsState()
    // BITB-320: localized "Please continue" user turn sent by the interrupted-reply button.
    val continuePrompt = stringResource(R.string.chat_continue_prompt)
    val chapterSheetState by viewModel.chapterSheetState.collectAsState()
    val churchFinderSheetState by viewModel.churchFinderSheetState.collectAsState()
    val availableTranslations by viewModel.availableTranslations.collectAsState()
    val preferredTranslation by viewModel.preferredTranslation.collectAsState()
    val multiWordNames by viewModel.multiWordNames.collectAsState()
    val localizedToEnglish by viewModel.localizedToEnglish.collectAsState()
    // Seed multi-word book names from the bundled fallback map so connector books (e.g.
    // "Song of Solomon", "Cantico dei Cantici") resolve offline / before the API loads, unioned
    // with any server-provided names. Number-prefixed keys ("1 samuele", "1. mose", "1 शमूएल")
    // are excluded: the numbered-prefix branch (Alt 1) already handles them via the generic book
    // pattern, and including them here would double-consume the "1 " prefix.
    //
    // CJK names are handled separately below via cjkBookNamesFrom(), which returns BOTH Han
    // (Chinese) and Hangul (Korean) names from the localized map. A non-empty CJK list makes
    // buildVerseRefRegex exclude Han AND Hangul from the generic book pattern, so every name of
    // either script must be in the explicit alternation or it would stop matching.
    val bundledMultiWord = remember {
        LOCALIZED_BOOK_TO_ENGLISH.keys.filter { it.contains(' ') && !it.first().isDigit() }
    }
    val allMultiWord = remember(multiWordNames) {
        (multiWordNames + bundledMultiWord).distinct().sortedByDescending { it.length }
    }
    // Extract CJK (Han) and Korean (Hangul) book names from the localized map for no-space
    // matching. Both scripts are required -- see cjkBookNamesFrom.
    val cjkBookNames = remember(localizedToEnglish) { cjkBookNamesFrom(localizedToEnglish) }
    val verseRefRegex = remember(allMultiWord, cjkBookNames) {
        buildVerseRefRegex(allMultiWord, cjkBookNames)
    }
    // BITB-119: Listen button availability (server flag + preference + an offline voice for the
    // UI language), re-evaluated when any of those inputs change.
    val canSpeak = remember(
        uiState.ttsServerEnabled,
        uiState.showListenButton,
        uiState.ttsEngineReady,
        uiState.currentLocale,
    ) { viewModel.canSpeak() }
    // Pause reading aloud (keeping the position) when the app is backgrounded or this screen is
    // left (BITB-205; the ViewModel stops it when it is cleared).
    val lifecycleOwner = LocalLifecycleOwner.current
    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_STOP) viewModel.pauseSpeaking()
            // BITB-471: a limit reached an hour or more ago is gone when the user comes back.
            if (event == Lifecycle.Event.ON_RESUME) viewModel.refreshSessionState()
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose {
            lifecycleOwner.lifecycle.removeObserver(observer)
            viewModel.pauseSpeaking()
        }
    }
    val listState = rememberLazyListState()
    val scope = rememberCoroutineScope()
    val uriHandler = LocalUriHandler.current
    val snackbarHostState = remember { SnackbarHostState() }
    var inputText by rememberSaveable { mutableStateOf("") }

    // Show the FAB only when the user has scrolled up from the bottom (i.e. the last item
    // in the list is not currently visible).
    val showScrollFab by remember {
        derivedStateOf {
            val layoutInfo = listState.layoutInfo
            val lastVisibleIndex = layoutInfo.visibleItemsInfo.lastOrNull()?.index
            lastVisibleIndex != null && lastVisibleIndex < layoutInfo.totalItemsCount - 1
        }
    }

    // Whether the church-finder bottom sheet should be open.
    var showChurchFinderSheet by rememberSaveable { mutableStateOf(false) }

    // Whether the verses panel should be open.
    var showVersesPanel by rememberSaveable { mutableStateOf(false) }

    // Whether the translation picker bottom sheet should be open.
    var showTranslationPicker by rememberSaveable { mutableStateOf(false) }

    // Whether the language picker bottom sheet should be open.
    var showLanguagePicker by rememberSaveable { mutableStateOf(false) }

    val drawerState = rememberDrawerState(initialValue = DrawerValue.Closed)

    // Feature Spotlight tour (BITB-054)
    var showTour by remember { mutableStateOf(false) }
    // One nullable slot per tour step (0 = drawer icon, 1 = translation chip,
    // 2 = language picker, 3 = message input). Each target writes its own slot,
    // so layout order can neither scramble the step order nor overflow an
    // index (the previous add(index, …) pattern could throw
    // IndexOutOfBoundsException if a later composable reported bounds first).
    val tourTargetSlots = remember { mutableStateListOf<SpotlightTarget?>(null, null, null, null) }

    // BITB-471: the limit also expires while its actions stay on screen.
    LaunchedEffect(uiState.isSessionLimitReached) {
        while (uiState.isSessionLimitReached) {
            kotlinx.coroutines.delay(60_000)
            viewModel.refreshSessionState()
        }
    }

    // Load existing conversation when navigated to a specific one.
    // Guard for the "new" route: only start a fresh conversation when the ViewModel
    // has no active in-memory conversation. This prevents rotation (which re-runs
    // this effect on the still-"new" route) from wiping an in-progress chat. It also
    // covers the locale-change path: setLocale() resets the thread itself (BITB-331) and the
    // caller navigates to chat/new; the ViewModel can survive the Activity recreate (it is
    // scoped to the back-stack entry), so this guard keeps the intent explicit.
    LaunchedEffect(conversationId) {
        when {
            conversationId == null || conversationId == "new" -> {
                val s = viewModel.uiState.value
                if (s.messages.isEmpty() && s.currentConversationId == null) {
                    viewModel.startNewConversation()
                }
            }
            else -> viewModel.loadConversation(conversationId)
        }
    }

    // Feature Spotlight tour trigger (BITB-054): show on first launch when chat is empty
    // and tour hasn't been seen yet. We wait for the first render (messages empty) to
    // ensure target composables are laid out and can report their bounds.
    val context = LocalContext.current
    LaunchedEffect(uiState.messages.isEmpty()) {
        if (uiState.messages.isEmpty() && !context.hasTourBeenSeen() && !showTour) {
            // Targets will be populated via onGloballyPositioned callbacks below.
            // We start the tour once all 4 bounds are captured.
            // Use a small delay to allow layout passes to complete.
            kotlinx.coroutines.delay(100)
            if (tourTargetSlots.all { it != null }) {
                showTour = true
            }
        }
    }

    // BITB-385: the tour highlights the menu icon with the drawer closed.
    LaunchedEffect(showTour) {
        if (showTour && drawerState.isOpen) drawerState.snapTo(DrawerValue.Closed)
    }

    // Auto-scroll to bottom when messages change, or when the follow-up chips
    // appear under the last message (BITB-149) — they push new content into
    // view below the last message item, so re-fire the scroll to reveal them.
    // The crisis card arrives after the reply row is added, so it re-fires the scroll too (BITB-542).
    val lastCrisisCard = uiState.messages.lastOrNull()?.crisisResources
    LaunchedEffect(uiState.messages.size, uiState.followUps, lastCrisisCard) {
        if (uiState.messages.isNotEmpty()) {
            listState.animateScrollToItem(uiState.messages.size - 1)
        }
    }

    // Show errors in snackbar only when there is no inline retry available.
    // Inline retry is shown when the last assistant message is in an error state.
    val hasInlineRetry = uiState.messages.lastOrNull()
        ?.let { it.role == Message.Role.ASSISTANT && it.isError }
        ?: false

    LaunchedEffect(uiState.error) {
        uiState.error?.let { error ->
            if (!hasInlineRetry && !uiState.isSessionLimitReached) {
                snackbarHostState.showSnackbar(error)
            }
            viewModel.clearError()
        }
    }

    // BITB-252: the TTS engine accepted speak() but never started; the reading was stopped.
    LaunchedEffect(uiState.speechNotice) {
        uiState.speechNotice?.let { notice ->
            snackbarHostState.showSnackbar(notice, duration = SnackbarDuration.Short)
            viewModel.clearSpeechNotice()
        }
    }

    // Church-finder bottom sheet
    if (showChurchFinderSheet) {
        ChurchFinderBottomSheet(
            churchFinderState = churchFinderSheetState,
            onSearch = viewModel::searchChurches,
            onDismiss = {
                showChurchFinderSheet = false
                viewModel.clearChurchFinderSheet()
            },
        )
    }

    // Verses sidebar panel
    if (showVersesPanel) {
        VersesPanel(
            allVerses = uiState.allVerses,
            messages = uiState.messages,
            chapterSheetState = chapterSheetState,
            preferredTranslation = preferredTranslation.takeIf { it.isNotBlank() }
                ?: uiState.detectedTranslation.takeIf { it.isNotBlank() }
                ?: uiState.allVerses.firstOrNull()?.translation?.takeIf { it.isNotBlank() },
            localizedToEnglish = localizedToEnglish,
            verseRefRegex = verseRefRegex,
            onLoadChapter = viewModel::loadChapter,
            onDismissSheet = viewModel::clearChapterSheet,
            onDismiss = { showVersesPanel = false },
        )
    }

    // Translation picker bottom sheet
    if (showTranslationPicker) {
        TranslationPickerBottomSheet(
            availableTranslations = availableTranslations,
            selectedTranslationId = preferredTranslation,
            onSelectTranslation = { id ->
                viewModel.setPreferredTranslation(id)
                showTranslationPicker = false
            },
            onDismiss = { showTranslationPicker = false },
        )
    }

    // Language picker bottom sheet
    if (showLanguagePicker) {
        LanguagePickerBottomSheet(
            currentLocale = uiState.currentLocale,
            onSelectLocale = { code ->
                // BITB-331: a language change opens a new chat (old one stays in history).
                if (viewModel.setLocale(code)) onNewConversation()
                showLanguagePicker = false
            },
            onDismiss = { showLanguagePicker = false },
        )
    }

    val conversations by conversationsViewModel.conversations.collectAsState()
    val topBarPolicy = chatTopBarPolicy(
        versesCount = uiState.allVerses.size,
        messagesCount = uiState.messages.size,
    )

    // BITB-385: the tour is a sibling of the drawer so it paints above it.
    Box(modifier = Modifier.fillMaxSize()) {
    ModalNavigationDrawer(
        drawerState = drawerState,
        drawerContent = {
            ChatHistoryDrawer(
                conversations = conversations,
                currentConversationId = uiState.currentConversationId,
                hasMessages = topBarPolicy.showClearConversationInDrawer,
                onNewChat = {
                    scope.launch { drawerState.close() }
                    onNewConversation()
                },
                onSelectConversation = { id ->
                    scope.launch { drawerState.close() }
                    onSelectConversation(id)
                },
                onOpenAllConversations = {
                    scope.launch { drawerState.close() }
                    onOpenAllConversations()
                },
                onClearConversation = {
                    scope.launch { drawerState.close() }
                    viewModel.clearConversation()
                },
                onOpenLanguagePicker = {
                    scope.launch { drawerState.close() }
                    showLanguagePicker = true
                },
                onOpenTranslationPicker = {
                    scope.launch { drawerState.close() }
                    showTranslationPicker = true
                },
                onOpenChurchFinder = {
                    scope.launch { drawerState.close() }
                    showChurchFinderSheet = true
                    viewModel.openChurchFinder()
                },
                onOpenSupport = {
                    scope.launch { drawerState.close() }
                    runCatching { uriHandler.openUri(donateUrl(DonateRef.DRAWER)) }
                },
                onOpenSettings = {
                    scope.launch { drawerState.close() }
                    onOpenSettings()
                },
            )
        },
    ) {
    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Text(
                        text = stringResource(R.string.app_name),
                        style = MaterialTheme.typography.titleMedium,
                    )
                },
                navigationIcon = {
                    IconButton(
                        onClick = { scope.launch { drawerState.open() } },
                        modifier = Modifier
                            .onGloballyPositioned { coordinates ->
                                tourTargetSlots[0] = SpotlightTarget(
                                    bounds = coordinates.boundsInWindow(),
                                    titleRes = R.string.tour_step_1_title,
                                    captionRes = R.string.tour_step_1_drawer,
                                )
                            }
                    ) {
                        Icon(
                            imageVector = Icons.Default.Menu,
                            contentDescription = stringResource(R.string.action_open_chat_history),
                        )
                    }
                },
                actions = {
                    // Verses panel icon — shown when there are related verses.
                    if (topBarPolicy.showVersesPanelInTopBar) {
                        IconButton(onClick = { showVersesPanel = true }) {
                            BadgedBox(
                                badge = {
                                    Badge { Text(uiState.allVerses.size.toString()) }
                                },
                            ) {
                                Icon(
                                    imageVector = Icons.AutoMirrored.Filled.MenuBook,
                                    contentDescription = stringResource(R.string.action_open_verses_panel),
                                )
                            }
                        }
                    }
                    // ── Bible translation chip ──────────────────────────────────
                    IconButton(
                        onClick = { showTranslationPicker = true },
                        modifier = Modifier
                            .onGloballyPositioned { coordinates ->
                                tourTargetSlots[1] = SpotlightTarget(
                                    bounds = coordinates.boundsInWindow(),
                                    titleRes = R.string.tour_step_2_title,
                                    captionRes = R.string.tour_step_2_translation,
                                )
                            }
                    ) {
                        Icon(
                            imageVector = Icons.AutoMirrored.Filled.MenuBook,
                            contentDescription = stringResource(R.string.drawer_change_bible_version),
                        )
                    }
                    // ── Language picker chip ────────────────────────────────────
                    IconButton(
                        onClick = { showLanguagePicker = true },
                        modifier = Modifier
                            .onGloballyPositioned { coordinates ->
                                tourTargetSlots[2] = SpotlightTarget(
                                    bounds = coordinates.boundsInWindow(),
                                    titleRes = R.string.tour_step_3_title,
                                    captionRes = R.string.tour_step_3_language,
                                )
                            }
                    ) {
                        Icon(
                            imageVector = Icons.Default.Language,
                            contentDescription = stringResource(R.string.drawer_change_language),
                        )
                    }
                    // ── New chat ───────────────────────────────────────────────
                    IconButton(onClick = onNewConversation) {
                        Icon(
                            imageVector = Icons.Default.Add,
                            contentDescription = stringResource(R.string.action_new_chat),
                        )
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.surface,
                ),
            )
        },
        snackbarHost = {
            SnackbarHost(snackbarHostState) { data ->
                Snackbar(snackbarData = data)
            }
        },
    ) { innerPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
                .imePadding()
                .navigationBarsPadding(),
        ) {
            Box(
                modifier = Modifier
                    .weight(1f)
                    .fillMaxWidth(),
            ) {
                // BITB-205: window bounds of the list, so each answer can pin its action rail.
                val viewportBounds = remember { ChatViewportBounds() }
                CompositionLocalProvider(LocalChatViewportBounds provides viewportBounds) {
                LazyColumn(
                    modifier = Modifier
                        .fillMaxSize()
                        .onGloballyPositioned { coordinates ->
                            val bounds = coordinates.boundsInWindow()
                            viewportBounds.top = bounds.top
                            viewportBounds.bottom = bounds.bottom
                        },
                    state = listState,
                ) {
                    if (uiState.messages.isEmpty()) {
                        item {
                            WelcomeBanner(
                                // BITB-081: an example question always sends on the
                                // first tap. No Turnstile-readiness gate here — the
                                // TurnstileInterceptor already waits for a token,
                                // fails open on timeout and retries once on 403.
                                onPromptSelected = { prompt ->
                                    onExamplePromptTapped(
                                        prompt = prompt,
                                        clearInput = { inputText = "" },
                                        sendMessage = viewModel::sendMessage,
                                    )
                                },
                                modifier = Modifier
                                    .padding(24.dp),
                            )
                        }
                    }

                    itemsIndexed(
                        items = uiState.messages,
                        key = { _, msg -> msg.id },
                    ) { index, message ->
                        val userMsg = if (message.role == Message.Role.ASSISTANT && index > 0) {
                            uiState.messages[index - 1].content
                        } else ""
                        // BITB-255: emergency/crisis contacts pinned ABOVE the reply.
                        message.crisisResources?.let { card ->
                            CrisisResourcesCard(
                                resources = card,
                                onCountrySelected = { code -> viewModel.onCrisisCountrySelected(message.id, code) },
                            )
                        }
                        ChatMessageItem(
                            message = message,
                            userMessage = userMsg,
                            chapterSheetState = chapterSheetState,
                            preferredTranslation = preferredTranslation.takeIf { it.isNotBlank() }
                                ?: uiState.detectedTranslation.takeIf { it.isNotBlank() }
                                ?: uiState.allVerses.firstOrNull()?.translation?.takeIf { it.isNotBlank() },
                            onLoadChapter = viewModel::loadChapter,
                            onDismissSheet = viewModel::clearChapterSheet,
                            onRetry = if (message.isError) viewModel::retryLastMessage else null,
                            onFeedback = { messageLocalId, rating, comment, reason ->
                                viewModel.submitFeedback(messageLocalId, rating, comment.ifBlank { null }, reason)
                            },
                            feedbackGiven = uiState.feedbackGiven[message.id],
                            verseRefRegex = verseRefRegex,
                            localizedToEnglish = localizedToEnglish,
                            showListen = canSpeak,
                            isSpeaking = uiState.speakingMessageId == message.id,
                            isPaused = uiState.pausedMessageId == message.id,
                            onToggleListen = {
                                viewModel.toggleSpeak(message, verseRefRegex, localizedToEnglish)
                            },
                            // BITB-320: only the latest reply offers Continue, and not mid-turn.
                            onContinue = if (
                                message.isInterrupted &&
                                index == uiState.messages.lastIndex &&
                                !uiState.isLoading
                            ) {
                                { viewModel.sendMessage(continuePrompt) }
                            } else null,
                        )
                        Spacer(modifier = Modifier.height(2.dp))

                        if (shouldShowFollowUps(
                                index = index,
                                lastIndex = uiState.messages.lastIndex,
                                role = message.role,
                                isLoading = uiState.isLoading,
                                isSessionLimitReached = uiState.isSessionLimitReached,
                                followUps = uiState.followUps,
                            )
                        ) {
                            FollowUpChips(
                                suggestions = uiState.followUps,
                                onSelect = { suggestion -> viewModel.sendMessage(suggestion) },
                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 4.dp),
                            )
                        }
                    }

                    // Church-finder inline card — appears in the message list after 5 interactions.
                    if (uiState.showChurchFinderInlineCard) {
                        item(key = "church_finder_inline") {
                            ChurchFinderBanner(
                                onFindChurch = {
                                    showChurchFinderSheet = true
                                    viewModel.openChurchFinder()
                                },
                                onDismiss = viewModel::dismissChurchFinderBanner,
                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
                            )
                        }
                    }
                }
                }

                // Scroll-to-bottom FAB — visible when the user has scrolled up from the bottom.
                if (showScrollFab) {
                    FloatingActionButton(
                        onClick = {
                            scope.launch {
                                val lastIndex = listState.layoutInfo.totalItemsCount - 1
                                if (lastIndex >= 0) listState.animateScrollToItem(lastIndex)
                            }
                        },
                        modifier = Modifier
                            .align(Alignment.BottomEnd)
                            .padding(16.dp),
                        containerColor = MaterialTheme.colorScheme.secondaryContainer,
                        contentColor = MaterialTheme.colorScheme.onSecondaryContainer,
                    ) {
                        Icon(
                            imageVector = Icons.Default.KeyboardArrowDown,
                            contentDescription = stringResource(R.string.action_scroll_to_bottom),
                        )
                    }
                }
            }

            HorizontalDivider()

            // Offline banner — shown whenever the device has no active internet connection.
            // The user can still read old session history, but sending new messages requires internet.
            if (uiState.isOffline) {
                Card(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 16.dp, vertical = 8.dp),
                    colors = CardDefaults.cardColors(
                        containerColor = MaterialTheme.colorScheme.errorContainer,
                    ),
                ) {
                    Row(
                        modifier = Modifier.padding(12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Icon(
                            imageVector = Icons.Default.WifiOff,
                            contentDescription = null,
                            tint = MaterialTheme.colorScheme.onErrorContainer,
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Text(
                            text = stringResource(R.string.offline_notice),
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onErrorContainer,
                        )
                    }
                }
            }

            // Session-limit actions — shown once the per-session limit is reached
            // (locally counted or HTTP 429 session_lifetime_limit). The invitation
            // text is already displayed as an assistant message above, so this only
            // surfaces the actions: "Continue this conversation" (primary,
            // non-destructive, BITB-156) and "Start New Session" (secondary, clears
            // the thread).
            if (uiState.isSessionLimitReached) {
                SessionLimitActions(
                    onContinueConversation = { viewModel.continueConversation() },
                    onStartNewSession = { viewModel.startNewConversation() },
                )
            }

            // Language-switch suggestion banner — shown when the backend detects typing
            // in a different language than the user's selected UI locale.
            uiState.languageSuggestion?.let { suggestedLocale ->
                LanguageSwitchBanner(
                    suggestedLocale = suggestedLocale,
                    onSwitch = {
                        // BITB-331: a language change opens a new chat.
                        if (viewModel.setLocale(suggestedLocale)) onNewConversation()
                    },
                    onDismiss = viewModel::dismissLanguageSuggestion,
                )
            }

            // Church-finder banner — shown above the input field after 3 interactions.
            if (uiState.showChurchFinderBanner) {
                ChurchFinderBanner(
                    onFindChurch = {
                        showChurchFinderSheet = true
                        viewModel.openChurchFinder()
                    },
                    onDismiss = viewModel::dismissChurchFinderBanner,
                )
            }

            // Turnstile WebView is mounted once globally in MainActivity so it
            // pre-warms during splash/conversations and outlives any single
            // screen.

            // Warm-up hint — shown when loading has been in-progress for >3 s with no response.
            if (uiState.isBackendWarming && uiState.isLoading) {
                Text(
                    text = stringResource(R.string.backend_warming_up),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(horizontal = 16.dp, vertical = 4.dp),
                )
            }

            ChatInputField(
                value = inputText,
                onValueChange = { inputText = it },
                onSend = { text ->
                    viewModel.sendMessage(text)
                    inputText = ""
                },
                onStop = { viewModel.cancelStream() },
                isLoading = uiState.isLoading,
                isTurnstileReady = uiState.isTurnstileReady,
                isSessionLimitReached = uiState.isSessionLimitReached,
                maxLength = uiState.maxMessageLength,
                modifier = Modifier
                    .onGloballyPositioned { coordinates ->
                        tourTargetSlots[3] = SpotlightTarget(
                            bounds = coordinates.boundsInWindow(),
                            titleRes = R.string.tour_step_4_title,
                            captionRes = R.string.tour_step_4_input,
                        )
                    },
            )
        }
    }
    } // ModalNavigationDrawer
    // Feature Spotlight overlay (BITB-054, BITB-385)
    if (showTour) {
        FeatureSpotlight(
            targets = tourTargetSlots.mapNotNull { it },
            onComplete = {
                context.markTourSeen()
                showTour = false
            },
        )
    }
    } // Box
}

@Composable
internal fun ChatHistoryDrawer(
    conversations: List<org.voxquieta.app.domain.models.Conversation>,
    currentConversationId: String?,
    hasMessages: Boolean,
    onNewChat: () -> Unit,
    onSelectConversation: (String) -> Unit,
    onOpenAllConversations: () -> Unit,
    onClearConversation: () -> Unit,
    onOpenLanguagePicker: () -> Unit,
    onOpenTranslationPicker: () -> Unit,
    onOpenChurchFinder: () -> Unit,
    onOpenSupport: () -> Unit,
    onOpenSettings: () -> Unit,
) {
    ModalDrawerSheet {
        Spacer(modifier = Modifier.height(16.dp))
        Text(
            text = stringResource(R.string.drawer_chat_history_title),
            style = MaterialTheme.typography.titleMedium,
            color = MaterialTheme.colorScheme.onSurface,
            modifier = Modifier.padding(horizontal = 24.dp, vertical = 8.dp),
        )
        NavigationDrawerItem(
            icon = {
                Icon(
                    imageVector = Icons.Default.Add,
                    contentDescription = null,
                )
            },
            label = { Text(stringResource(R.string.action_new_chat)) },
            selected = false,
            onClick = onNewChat,
            modifier = Modifier.padding(horizontal = 12.dp),
        )
        HorizontalDivider(modifier = Modifier.padding(vertical = 8.dp))
        if (conversations.isEmpty()) {
            Text(
                text = stringResource(R.string.drawer_no_conversations),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(horizontal = 24.dp, vertical = 8.dp),
            )
        } else {
            // Show up to 20 recent conversations; the "See all" link below
            // navigates to the full list when there are more.
            LazyColumn(
                modifier = Modifier
                    .weight(1f, fill = false)
                    .fillMaxWidth(),
            ) {
                items(
                    items = conversations.take(20),
                    key = { it.id },
                ) { conversation ->
                    NavigationDrawerItem(
                        label = {
                            Text(
                                text = conversation.title,
                                maxLines = 1,
                                style = MaterialTheme.typography.bodyMedium,
                            )
                        },
                        selected = conversation.id == currentConversationId,
                        onClick = { onSelectConversation(conversation.id) },
                        modifier = Modifier.padding(horizontal = 12.dp),
                        colors = NavigationDrawerItemDefaults.colors(),
                    )
                }
            }
            if (conversations.size > 20) {
                NavigationDrawerItem(
                    label = { Text(stringResource(R.string.drawer_see_all_conversations)) },
                    selected = false,
                    onClick = onOpenAllConversations,
                    modifier = Modifier.padding(horizontal = 12.dp),
                )
            }
        }
        HorizontalDivider(modifier = Modifier.padding(vertical = 8.dp))
        if (hasMessages) {
            NavigationDrawerItem(
                icon = {
                    Icon(
                        imageVector = Icons.Default.Delete,
                        contentDescription = null,
                    )
                },
                label = { Text(stringResource(R.string.action_clear_conversation)) },
                selected = false,
                onClick = onClearConversation,
                modifier = Modifier.padding(horizontal = 12.dp),
            )
        }
        HorizontalDivider(modifier = Modifier.padding(vertical = 8.dp))
        NavigationDrawerItem(
            icon = {
                Icon(
                    imageVector = Icons.Default.Language,
                    contentDescription = null,
                )
            },
            label = { Text(stringResource(R.string.drawer_change_language)) },
            selected = false,
            onClick = onOpenLanguagePicker,
            modifier = Modifier.padding(horizontal = 12.dp),
        )
        NavigationDrawerItem(
            icon = {
                Icon(
                    imageVector = Icons.AutoMirrored.Filled.MenuBook,
                    contentDescription = null,
                )
            },
            label = { Text(stringResource(R.string.drawer_change_bible_version)) },
            selected = false,
            onClick = onOpenTranslationPicker,
            modifier = Modifier.padding(horizontal = 12.dp),
        )
        NavigationDrawerItem(
            icon = {
                Icon(
                    imageVector = Icons.Default.LocationOn,
                    contentDescription = null,
                )
            },
            label = { Text(stringResource(R.string.drawer_search_community)) },
            selected = false,
            onClick = onOpenChurchFinder,
            modifier = Modifier.padding(horizontal = 12.dp),
        )
        NavigationDrawerItem(
            icon = {
                Icon(
                    imageVector = Icons.Default.FavoriteBorder,
                    contentDescription = null,
                )
            },
            label = { Text(stringResource(R.string.drawer_support_us)) },
            selected = false,
            onClick = onOpenSupport,
            modifier = Modifier.padding(horizontal = 12.dp),
        )
        HorizontalDivider(modifier = Modifier.padding(vertical = 8.dp))
        NavigationDrawerItem(
            icon = {
                Icon(
                    imageVector = Icons.Default.Settings,
                    contentDescription = null,
                )
            },
            label = { Text(stringResource(R.string.action_open_settings)) },
            selected = false,
            onClick = onOpenSettings,
            modifier = Modifier.padding(horizontal = 12.dp),
        )
        Spacer(modifier = Modifier.height(16.dp))
    }
}

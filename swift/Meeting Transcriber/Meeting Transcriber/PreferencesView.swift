import AppKit
import SwiftUI

private enum PreferencesTab: String {
    case storage
    case localAI
    case meetings
    case voices
}

struct PreferencesView: View {
    @State private var selectedTab: PreferencesTab = .storage

    @State private var performanceProfile =
        "Auto"

    @State private var outputDir = ""
    @State private var archiveDir = ""
    @State private var recordingsDir = ""
    @State private var backupMirrorDir = ""
    @State private var backupKeepLocal = 20
    @State private var backupKeepMirror = 60
    @State private var backupStatus = BackupStatus.empty
    @State private var backupMessage: String?
    @State private var isBackingUp = false
    @State private var llmBackend = "auto"
    @State private var llmModel = ""
    @State private var llmContextSize = 0
    @State private var m4aRetentionDays = 30
    @State private var archivedM4aRetentionDays =
        365

    @State private var backendOptions:
        [BackendOption] = []

    @State private var resolvedLLMBackend:
        ResolvedLLMBackend?

    @State private var performanceProfiles:
        [String] = []

    @State private var performanceProfileOptions:
        [PerformanceProfileOption] = []

    @State private var hardwareProfile:
        HardwareProfileSummary?

    @State private var resolvedPerformanceProfile:
        ResolvedPerformanceProfile?

    @State private var contextSizeOptions:
        [ContextSizeOption] = []

    @State private var installedModels:
        [String] = []

    @State private var installedMLXModels:
        [MLXModelChoice] = []

    @State private var mlxModel = ""

    @State private var modelStatus =
        "Checking…"

    @State private var archiveStatus =
        "Checking…"

    @State private var isLoading = false
    @State private var isSaving = false

    @State private var errorMessage:
        String?

    @State private var savedMessage:
        String?

    @State private var runtimePreviewGeneration = 0

    private let backend =
        BackendService()

    private var selectedBackendDescription: String? {
        backendOptions
            .first {
                $0.value == llmBackend
            }?
            .description
    }

    private var ollamaModelLabel: String {
        llmBackend == "ollama"
            ? "Ollama model"
            : "Ollama fallback model"
    }

    private var effectiveModelStatus: String {
        guard let resolved = resolvedLLMBackend else {
            return modelStatus
        }
        if resolved.resolvedName == "mlx" {
            return resolved.mlxAvailable
                ? "MLX ready"
                : "mlx-lm not installed"
        }
        return modelStatus
    }

    private var selectedProfileDescription: String? {
        performanceProfileOptions
            .first {
                $0.name == performanceProfile
            }?
            .description
    }

    var body: some View {
        VStack(spacing: 0) {
            TabView(selection: $selectedTab) {
                storageTab
                    .tabItem {
                        Label("Storage", systemImage: "externaldrive")
                    }
                    .tag(PreferencesTab.storage)

                localAITab
                    .tabItem {
                        Label("Local AI", systemImage: "cpu")
                    }
                    .tag(PreferencesTab.localAI)

                MeetingsPreferencesTab()
                    .tabItem {
                        Label("Meetings", systemImage: "list.bullet.rectangle")
                    }
                    .tag(PreferencesTab.meetings)

                VoicesPreferencesTab()
                    .tabItem {
                        Label("Voices", systemImage: "waveform")
                    }
                    .tag(PreferencesTab.voices)
            }

            if selectedTab != .meetings && selectedTab != .voices {
                bottomBar
            }
        }
        .padding(12)
        .frame(
            width: 720,
            height: 720
        )
        .onChange(of: llmBackend) { _, _ in
            Task {
                await refreshResolvedBackendPreview()
            }
        }
        .onChange(of: performanceProfile) { _, _ in
            Task {
                await refreshResolvedRuntimePreview()
            }
        }
        .onChange(of: llmContextSize) { _, _ in
            Task {
                await refreshResolvedRuntimePreview()
            }
        }
        .task {
            await loadPreferences(
                preserveEdits:
                    false
            )
        }
        .alert(
            "Preferences Saved",
            isPresented: Binding(
                get: {
                    savedMessage != nil
                },
                set: { showing in
                    if !showing {
                        savedMessage = nil
                    }
                }
            )
        ) {
            Button(
                "OK",
                role: .cancel
            ) {
                savedMessage = nil
            }
        } message: {
            Text(
                savedMessage ?? ""
            )
        }
    }


    private var storageTab: some View {
        Form {
            Section("Folders") {
                pathRow(
                    label: "Recordings folder",
                    value: $recordingsDir,
                    buttonTitle: "Choose…"
                ) {
                    chooseFolder(binding: $recordingsDir)
                }

                Text("Add Recordings… opens here by default. You can still browse elsewhere.")
                    .font(.caption)
                    .foregroundStyle(.secondary)

                pathRow(
                    label: "Working folder",
                    value: $outputDir,
                    buttonTitle: "Choose…"
                ) {
                    chooseFolder(binding: $outputDir)
                }

                pathRow(
                    label: "Archive folder",
                    value: $archiveDir,
                    buttonTitle: "Choose…"
                ) {
                    chooseFolder(binding: $archiveDir)
                }

                LabeledContent("Archive status") {
                    Text(archiveStatus)
                        .foregroundStyle(
                            archiveStatus == "Available"
                                ? .green
                                : .secondary
                        )
                }
            }

            Section("Recording Retention") {
                Stepper(
                    value:
                        $m4aRetentionDays,
                    in: 0...3650
                ) {
                    LabeledContent(
                        "Local M4A retention"
                    ) {
                        Text(
                            retentionText(
                                m4aRetentionDays
                            )
                        )
                    }
                }

                Stepper(
                    value:
                        $archivedM4aRetentionDays,
                    in: 0...3650
                ) {
                    LabeledContent(
                        "Archived M4A retention"
                    ) {
                        Text(
                            retentionText(
                                archivedM4aRetentionDays
                            )
                        )
                    }
                }

                Text(
                    "0 days means Forever for archived recordings."
                )
                .font(.caption)
                .foregroundStyle(
                    .secondary
                )
            }

            BackupSettingsSection(
                mirrorDir: $backupMirrorDir,
                keepLocal: $backupKeepLocal,
                keepMirror: $backupKeepMirror,
                status: backupStatus,
                message: backupMessage,
                isBusy: isBackingUp,
                chooseFolder: {
                    chooseFolder(binding: $backupMirrorDir)
                },
                backUpNow: {
                    Task {
                        await backUpNow()
                    }
                }
            )
        }
        .formStyle(.grouped)
    }

    private var localAITab: some View {
        Form {
            Section("AI Engine") {
                Picker(
                    "AI backend",
                    selection: $llmBackend
                ) {
                    ForEach(backendOptions) { option in
                        Text(option.label)
                            .tag(option.value)
                    }
                }
                .frame(maxWidth: 360)

                if let backendDescription = selectedBackendDescription {
                    Text(backendDescription)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                }

                if let resolvedBackend = resolvedLLMBackend {
                    LabeledContent("Effective backend") {
                        Text(
                            resolvedBackend.requestedName == "auto"
                                ? "Auto → \(resolvedBackend.resolvedName.uppercased())"
                                : resolvedBackend.resolvedName.uppercased()
                        )
                        .fontWeight(.semibold)
                    }

                    LabeledContent("Effective model") {
                        Text(resolvedBackend.effectiveModel)
                            .textSelection(.enabled)
                    }

                    Text(resolvedBackend.reason)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                }

                if !installedMLXModels.isEmpty {
                    Picker(
                        "MLX model",
                        selection: $mlxModel
                    ) {
                        ForEach(installedMLXModels) { choice in
                            Text(choice.label)
                                .tag(choice.name)
                        }
                    }
                    .frame(maxWidth: 560)

                    Text(
                        "Models downloaded to this Mac. Choose one and click Save; "
                            + "it is used the next time a meeting is processed. "
                            + "“Tested” models have been run on real meetings."
                    )
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                }

                HStack {
                    Picker(
                        ollamaModelLabel,
                        selection:
                            $llmModel
                    ) {
                        ForEach(
                            installedModels,
                            id: \.self
                        ) { model in
                            Text(model)
                                .tag(model)
                        }
                    }
                    .frame(
                        minWidth: 260
                    )

                    Button {
                        Task {
                            await loadPreferences(
                                preserveEdits:
                                    true
                            )
                        }
                    } label: {
                        Label(
                            "Refresh Models",
                            systemImage:
                                "arrow.clockwise"
                        )
                    }
                    .disabled(isLoading)
                }

                LabeledContent(
                    "Model status"
                ) {
                    Text(effectiveModelStatus)
                        .foregroundStyle(
                            effectiveModelStatus == "Installed"
                                || effectiveModelStatus == "MLX ready"
                                ? .green
                                : .secondary
                        )
                }

            }

            Section("Performance") {
                Picker(
                    "Performance profile",
                    selection:
                        $performanceProfile
                ) {
                    ForEach(
                        performanceProfiles,
                        id: \.self
                    ) { profile in
                        Text(profile)
                            .tag(profile)
                    }
                }
                .frame(
                    maxWidth: 360
                )

                if let profileDescription =
                    selectedProfileDescription
                {
                    Text(profileDescription)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .fixedSize(
                            horizontal: false,
                            vertical: true
                        )
                }

                if let hardware = hardwareProfile {
                    LabeledContent(
                        "Detected hardware"
                    ) {
                        VStack(
                            alignment: .trailing,
                            spacing: 2
                        ) {
                            Text(hardware.displayLabel)
                                .fontWeight(.medium)

                            if !hardware.performanceClass.isEmpty {
                                Text(hardware.performanceClass)
                                    .font(.caption)
                                    .foregroundStyle(.secondary)
                            }
                        }
                    }
                }

                if let resolved =
                    resolvedPerformanceProfile
                {
                    LabeledContent(
                        "Effective profile"
                    ) {
                        Text(
                            resolved.requestedName == "Auto"
                                ? "Auto → \(resolved.resolvedName)"
                                : resolved.resolvedName
                        )
                        .fontWeight(.semibold)
                    }

                    LabeledContent(
                        "Context mode"
                    ) {
                        VStack(
                            alignment: .trailing,
                            spacing: 2
                        ) {
                            Text(
                                resolved.contextMode == "override"
                                    ? "Override"
                                    : "Profile default"
                            )
                            .fontWeight(.medium)

                            Text(
                                "\(resolved.contextSizeTokens.formatted()) tokens"
                            )
                            .font(.caption)
                            .foregroundStyle(.secondary)
                        }
                    }

                    LabeledContent(
                        "Direct budget"
                    ) {
                        Text(
                            "\(resolved.directTokenBudget.formatted()) tokens"
                        )
                    }

                    Text(resolved.reason)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .fixedSize(
                            horizontal: false,
                            vertical: true
                        )
                }

            }

            Section("Advanced") {
                Picker(
                    "Context override",
                    selection:
                        $llmContextSize
                ) {
                    ForEach(
                        contextSizeOptions
                    ) { option in
                        Text(option.label)
                            .tag(
                                option.value
                            )
                    }
                }
                .frame(
                    maxWidth: 360
                )

                Text(
                    "Leave Context override at Profile default unless you are intentionally testing a specific context window. Manual performance profiles stay fixed; Auto re-evaluates this Mac and selects the appropriate tier."
                )
                .font(.caption)
                .foregroundStyle(.secondary)
            }
        }
        .formStyle(.grouped)
    }

    private var bottomBar: some View {
        VStack(alignment: .leading, spacing: 8) {
            if let errorMessage {
                Text(errorMessage)
                    .foregroundStyle(.red)
                    .textSelection(.enabled)
            }

            HStack {
                if isLoading || isSaving {
                    ProgressView()
                        .controlSize(.small)
                }

                Spacer()

                Button("Reload") {
                    Task {
                        await loadPreferences(
                            preserveEdits: false
                        )
                    }
                }
                .disabled(isLoading || isSaving)

                Button("Save") {
                    Task {
                        await save()
                    }
                }
                .buttonStyle(.borderedProminent)
                .disabled(isLoading || isSaving)
            }
        }
        .padding(.horizontal, 12)
        .padding(.top, 8)
    }

    private func loadBackupSettings(
        preserveEdits: Bool
    ) async {
        guard let response = try? await backend.loadBackupSettings() else {
            return
        }

        backupStatus = response.status

        if !preserveEdits {
            backupMirrorDir = response.settings.mirrorDir
            backupKeepLocal = response.settings.keepLocal
            backupKeepMirror = response.settings.keepMirror
        }
    }

    /// Saves the backup settings first so the folder you just chose is
    /// the one used, then runs a backup.
    private func backUpNow() async {
        guard !isBackingUp else {
            return
        }

        isBackingUp = true
        backupMessage = nil
        errorMessage = nil

        defer {
            isBackingUp = false
        }

        do {
            _ = try await backend.saveBackupSettings(
                mirrorDir: backupMirrorDir,
                keepLocal: backupKeepLocal,
                keepMirror: backupKeepMirror
            )

            let result = try await backend.runBackupNow()
            backupMessage = backupResultText(result)
            await loadBackupSettings(preserveEdits: true)
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    private func backupResultText(
        _ result: BackupRunResponse
    ) -> String {
        var text: String = result.reason

        if let mirror = result.mirror, mirror.status != "off" {
            text += " Second folder: " + mirror.reason
        }

        return text
    }

    @ViewBuilder
    private func pathRow(
        label: String,
        value: Binding<String>,
        buttonTitle: String,
        choose:
            @escaping () -> Void
    ) -> some View {
        HStack {
            TextField(
                label,
                text: value
            )

            Button(
                buttonTitle,
                action: choose
            )
        }
    }

    @MainActor
    private func loadPreferences(
        preserveEdits: Bool
    ) async {
        guard !isLoading else {
            return
        }

        isLoading = true
        errorMessage = nil

        defer {
            isLoading = false
        }

        do {
            let response =
                try await backend
                    .loadPreferences()

            backendOptions =
                response
                    .backendOptions

            resolvedLLMBackend =
                response
                    .resolvedLLMBackend

            performanceProfiles =
                response
                    .performanceProfiles

            performanceProfileOptions =
                response
                    .performanceProfileOptions

            hardwareProfile =
                response
                    .hardwareProfile

            resolvedPerformanceProfile =
                response
                    .resolvedPerformanceProfile

            contextSizeOptions =
                response
                    .contextSizeOptions

            installedModels =
                response
                    .installedModels

            installedMLXModels =
                response
                    .installedMlxModels ?? []

            modelStatus =
                response
                    .modelStatus

            archiveStatus =
                response
                    .archiveStatus

            await loadBackupSettings(
                preserveEdits: preserveEdits
            )

            if !preserveEdits {
                performanceProfile =
                    response
                        .settings
                        .performanceProfile

                llmBackend =
                    response
                        .settings
                        .llmBackend

                outputDir =
                    response
                        .settings
                        .outputDir

                archiveDir =
                    response
                        .settings
                        .archiveDir

                recordingsDir =
                    response
                        .settings
                        .recordingsDir

                llmModel =
                    response
                        .settings
                        .llmModel

                // Select the matching downloaded model, so a difference in
                // letter case in settings.json cannot leave the picker blank.
                mlxModel =
                    response
                        .installedMlxModels?
                        .first { $0.inUse }?
                        .name
                    ?? response
                        .settings
                        .mlxModel

                llmContextSize =
                    response
                        .settings
                        .llmContextSize

                m4aRetentionDays =
                    response
                        .settings
                        .m4aRetentionDays

                archivedM4aRetentionDays =
                    response
                        .settings
                        .archivedM4aRetentionDays
            } else if
                !installedModels
                    .contains(
                        llmModel
                    ),
                !llmModel.isEmpty
            {
                installedModels.append(
                    llmModel
                )
            }

        } catch {
            errorMessage =
                error.localizedDescription
        }
    }

    @MainActor
    private func refreshResolvedBackendPreview() async {
        guard !llmBackend.isEmpty else {
            return
        }

        do {
            resolvedLLMBackend = try await backend
                .previewLLMBackend(
                    llmBackend: llmBackend
                )
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    @MainActor
    private func refreshResolvedRuntimePreview() async {
        guard !performanceProfile.isEmpty else {
            return
        }

        runtimePreviewGeneration += 1
        let generation = runtimePreviewGeneration

        do {
            let preview = try await backend
                .previewPerformanceProfile(
                    performanceProfile: performanceProfile,
                    llmContextSize: llmContextSize
                )

            guard generation == runtimePreviewGeneration else {
                return
            }

            resolvedPerformanceProfile = preview
        } catch {
            guard generation == runtimePreviewGeneration else {
                return
            }
            errorMessage = error.localizedDescription
        }
    }

    @MainActor
    private func save() async {
        guard !isSaving else {
            return
        }

        isSaving = true
        errorMessage = nil

        defer {
            isSaving = false
        }

        do {
            let response =
                try await backend
                    .savePreferences(
                        performanceProfile:
                            performanceProfile,
                        llmBackend:
                            llmBackend,
                        outputDir:
                            outputDir,
                        archiveDir:
                            archiveDir,
                        recordingsDir:
                            recordingsDir,
                        llmModel:
                            llmModel,
                        llmContextSize:
                            llmContextSize,
                        m4aRetentionDays:
                            m4aRetentionDays,
                        archivedM4aRetentionDays:
                            archivedM4aRetentionDays,
                        mlxModel:
                            mlxModel
                    )

            _ = try await backend.saveBackupSettings(
                mirrorDir: backupMirrorDir,
                keepLocal: backupKeepLocal,
                keepMirror: backupKeepMirror
            )

            savedMessage =
                response.message

            await loadPreferences(
                preserveEdits: false
            )

        } catch {
            errorMessage =
                error.localizedDescription
        }
    }

    @MainActor
    private func chooseFolder(
        binding:
            Binding<String>
    ) {
        let panel =
            NSOpenPanel()

        panel.canChooseFiles =
            false

        panel.canChooseDirectories =
            true

        panel.allowsMultipleSelection =
            false

        panel.prompt = "Choose"

        let current =
            binding
                .wrappedValue

        if !current.isEmpty {
            panel.directoryURL =
                URL(
                    fileURLWithPath:
                        current,
                    isDirectory:
                        true
                )
        }

        guard let parentWindow =
            NSApp.keyWindow
                ?? NSApp.mainWindow
        else {
            panel.begin {
                response in

                guard
                    response == .OK,
                    let selected =
                        panel.url
                else {
                    return
                }

                Task {
                    @MainActor in
                    binding.wrappedValue =
                        selected.path
                }
            }

            return
        }

        panel.beginSheetModal(
            for: parentWindow
        ) {
            response in

            guard
                response == .OK,
                let selected =
                    panel.url
            else {
                return
            }

            Task {
                @MainActor in
                binding.wrappedValue =
                    selected.path
            }
        }
    }

    private func retentionText(
        _ days: Int
    ) -> String {
        if days == 0 {
            return "Forever"
        }

        return
            "\(days) day"
            + (days == 1 ? "" : "s")
    }
}

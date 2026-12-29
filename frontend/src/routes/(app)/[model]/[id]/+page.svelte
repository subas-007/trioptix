<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import DetailView from '#lib/components/DetailView.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import AutocompleteSelect from '#lib/components/fields/AutocompleteSelect.svelte';
	import RequirementTree, { type TreeNode } from '#lib/components/RequirementTree.svelte';
	import RiskMatrixGrid, { isDrawable, type MatrixDefinition } from '#lib/components/RiskMatrixGrid.svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { getModel, labelOf, type RelatedDef } from '#lib/utils/crud.ts';
	import { formatBytes, formatDate, formatValue } from '#lib/utils/format.ts';
	import EvidenceUploadForm from '#lib/components/EvidenceUploadForm.svelte';
	import ConfirmModal from '#lib/components/Modals/ConfirmModal.svelte';
	import QuestionnaireQuestions from '#lib/components/questionnaires/QuestionnaireQuestions.svelte';
	import QuestionnaireSends from '#lib/components/questionnaires/QuestionnaireSends.svelte';
	import type { Question } from '#lib/components/QuestionAnswers.svelte';
	import ModalFrame from '#lib/components/Modals/ModalFrame.svelte';
	import Select from '#lib/components/fields/Select.svelte';
	import TextArea from '#lib/components/fields/TextArea.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import NumberField from '#lib/components/fields/NumberField.svelte';
	import type { ApiObject, Ref } from '#lib/types.ts';
	import StatusBadge from '#lib/components/StatusBadge.svelte';
	import Tickets from '#lib/components/Tickets.svelte';

	let { data, form } = $props();
	const def = $derived(getModel(data.urlModel)!);
	const members = $derived((data.obj.users as Ref[] | undefined) ?? []);
	const isSelf = $derived(data.urlModel === 'users' && data.obj.id === data.user.id);
	let toAdd = $state<string[]>([]);
	const usersDef = getModel('users')!;
	const treeNodes = $derived((data.tree?.children ?? []) as TreeNode[]);
	const groupNames = $derived(
		Object.fromEntries(
			((data.obj.implementation_groups_definition as { ref_id: string; name: string }[] | null) ?? []).map(
				(g) => [g.ref_id, g.name]
			)
		)
	);
	const matrix = $derived(data.obj.json_definition as MatrixDefinition | undefined);

	const done = (text: string) => () => {
		return async ({ result, update }: { result: { type: string }; update: () => Promise<void> }) => {
			// A duplicate answers with a redirect to the copy; the toast follows the server's answer.
			if (result.type === 'success' || result.type === 'redirect') toast.success(text);
			await update();
		};
	};
	const relatedRows = (id: string) => data.related.find((r) => r.id === id);
	const objRights = $derived((data.obj.permissions ?? {}) as Record<string, boolean>);
	// R2-6: evidence upload links.
	let linkCopied = $state(false);
	let requestBusy = $state(false);
	const REQUEST_STATE: Record<string, () => string> = {
		open: () => m.er_state_open(),
		used: () => m.er_state_used(),
		expired: () => m.er_state_expired(),
		revoked: () => m.er_state_revoked()
	};
	const DAY_OPTIONS = [1, 3, 7, 14, 30].map((d) => ({ value: String(d), label: m.er_days({ count: d }) }));
	const requestErrors = $derived(
		form && 'requestErrors' in form ? (form.requestErrors as Record<string, string[]>) : {}
	);
	async function copyLink(link: string) {
		await navigator.clipboard.writeText(link);
		linkCopied = true;
	}

	// Workflow actions the API offers this user on this object, in the model's order.
	const offered = $derived(
		new Set(
			(
				((data.obj.permissions as Record<string, unknown> | undefined)?.actions as string[] | undefined) ?? []
			).map(String)
		)
	);
	const steps = $derived(Object.entries(def.workflow ?? {}).filter(([name]) => offered.has(name)));
	let stepOpen = $state(false);
	let stepName = $state('');
	let stepBusy = $state(false);
	let stepError = $state<string | null>(null);
	const step = $derived(def.workflow?.[stepName]);
	const askStep = (name: string) => {
		stepName = name;
		stepError = null;
		stepOpen = true;
	};

	// Incidents: entries a person adds; status and severity changes are recorded by the system.
	const MANUAL_TYPES = new Set(['detection', 'mitigation', 'observation']);
	const entryTypes = $derived(
		(data.choices['timeline-entries/entry_type'] ?? []).filter((c) => MANUAL_TYPES.has(String(c.value)))
	);
	const timelineErrors = $derived(
		(form && 'timelineErrors' in form ? form.timelineErrors : null) as Record<string, string[]> | null
	);
	let entryForm = $state<HTMLFormElement | null>(null);

	// R3-1: an administrator removes another user's second factors, after a yes.
	let resetOpen = $state(false);
	let resetBusy = $state(false);
	let resetError = $state<string | null>(null);
	let resetForm = $state<HTMLFormElement | null>(null);
</script>

{#key data.obj.id}
	<DetailView urlModel={data.urlModel} obj={data.obj} choices={data.choices} schema={data.schema}>
		{#snippet actions()}
			{#each steps as [name, s] (name)}
				{#if s.note || s.confirm}
					<button
						type="button"
						class={s.primary ? 'btn-primary' : 'btn-secondary'}
						onclick={() => askStep(name)}
					>
						{s.label()}
					</button>
				{:else}
					<form method="POST" action="?/workflow" {@attach fromAction(enhance, () => done(m.updated()))}>
						<input type="hidden" name="action" value={name} />
						<button type="submit" class={s.primary ? 'btn-primary' : 'btn-secondary'}>{s.label()}</button>
					</form>
				{/if}
			{/each}
			{#if def.duplicate && objRights.duplicate}
				<form method="POST" action="?/duplicate" {@attach fromAction(enhance, () => done(m.duplicated()))}>
					<button type="submit" class="btn-secondary">{m.duplicate()}</button>
				</form>
			{/if}
			{#if def.activation && data.obj.permissions?.change && !isSelf}
				<form
					method="POST"
					action={data.obj.is_active ? '?/deactivate' : '?/activate'}
					{@attach fromAction(enhance, () => done(m.updated()))}
				>
					<button type="submit" class="btn-secondary">
						{data.obj.is_active ? m.deactivate() : m.activate()}
					</button>
				</form>
			{/if}
			{#if data.urlModel === 'users' && data.user.is_admin && !isSelf}
				<button
					type="button"
					class="btn-secondary"
					onclick={() => {
						resetError = null;
						resetOpen = true;
					}}
				>
					{m.tf_reset()}
				</button>
			{/if}
		{/snippet}

		{#if def.notice?.(data.obj)}
			<p role="status" class="card px-4 py-3 text-sm text-text-muted">{def.notice(data.obj)}</p>
		{/if}
		{#if form?.actionError}
			<ErrorBanner messages={form.actionError} />
		{/if}

		{#if def.tree}
			<section aria-labelledby="tree-heading" class="card">
				<h2 id="tree-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
					{m.tree_title()}
				</h2>
				{#if data.treeError}
					<div class="p-4">
						<ErrorBanner
							messages={data.treeError}
							onretry={() => goto(page.url.href, { refreshAll: true })}
						/>
					</div>
				{:else if treeNodes.length}
					<RequirementTree nodes={treeNodes} groups={groupNames} />
				{:else}
					<EmptyState title={m.empty_title({ name: m.tree_title().toLowerCase() })} body={m.tree_empty()} />
				{/if}
			</section>
		{/if}

		{#if def.matrix}
			<section aria-labelledby="matrix-heading" class="card">
				<h2 id="matrix-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
					{m.matrix_title()}
				</h2>
				{#if isDrawable(matrix)}
					<div class="pt-3"><RiskMatrixGrid definition={matrix} /></div>
				{:else}
					<p class="p-4 text-sm text-text-muted">{m.matrix_invalid()}</p>
				{/if}
			</section>
		{/if}

		{#if def.revisions}
			{@render revisionTable()}
			{#if data.canRequest}{@render requestSection()}{/if}
		{/if}

		{#if def.timeline}
			{@render timelineSection()}
		{/if}

		{#if def.tickets}
			<Tickets
				tickets={data.tickets}
				failed={data.ticketsFailed}
				canOpen={data.canOpenTicket}
				connections={data.ticketConnections}
				defaultSummary={String(data.title)}
				form={form as Record<string, unknown> | null}
			/>
		{/if}

		{#if def.questionnaire}
			<QuestionnaireQuestions
				questions={(data.obj.questions as Question[] | undefined) ?? []}
				canChange={Boolean(data.obj.permissions?.change)}
			/>
		{/if}
		{#if data.sendable}
			<QuestionnaireSends
				sent={data.sent}
				failed={data.sentFailed}
				canSend={data.canSend}
				forms={def.questionnaire ? null : data.forms}
				form={form as Record<string, unknown> | null}
			/>
		{/if}

		{#each (def.related ?? []).filter((rel) => relatedRows(rel.id)) as rel (rel.id)}
			{@render relatedTable(rel, relatedRows(rel.id))}
		{/each}

		{#if def.members}
			<section aria-labelledby="members-heading" class="card">
				<h2 id="members-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
					{m.members()}
				</h2>
				{#if members.length}
					<div class="relative overflow-x-auto">
						<table class="w-full text-left text-sm">
							<thead class="border-b border-border bg-page text-text-muted">
								<tr>
									<th scope="col" class="h-10 px-4 font-medium">{m.f_user()}</th>
									<th scope="col" class="h-10 px-4 text-right font-medium">
										<span class="sr-only">{m.actions()}</span>
									</th>
								</tr>
							</thead>
							<tbody>
								{#each members as member (member.id)}
									<tr class="border-b border-border last:border-0">
										<td class="h-11 px-4 text-text">
											<a class="link" href="/users/{member.id}">{member.str}</a>
										</td>
										<td class="h-11 px-4 text-right">
											{#if data.obj.permissions?.change}
												<form
													method="POST"
													action="?/members"
													{@attach fromAction(enhance, () => done(m.updated()))}
												>
													<input type="hidden" name="remove" value={member.id} />
													<button
														type="submit"
														class="btn-ghost h-8 text-danger-text hover:text-danger-text"
														aria-label="{m.remove()} {member.str}"
													>
														{m.remove()}
													</button>
												</form>
											{/if}
										</td>
									</tr>
								{/each}
							</tbody>
						</table>
					</div>
				{:else}
					<EmptyState
						title={m.empty_title({ name: m.members().toLowerCase() })}
						body={data.obj.permissions?.change ? m.members_empty_can_add() : m.empty_cannot_add()}
					/>
				{/if}
				{#if data.obj.permissions?.change}
					<form
						method="POST"
						action="?/members"
						class="flex flex-wrap items-end gap-3 border-t border-border p-4"
						{@attach fromAction(enhance, () => () => async ({ result, update }) => {
							if (result.type === 'success') {
								toast.success(m.updated());
								toAdd = [];
							}
							await update();
						})}
					>
						<div class="min-w-64 flex-1">
							<AutocompleteSelect
								name="add"
								label={m.add_member()}
								multiple
								bind:value={toAdd}
								endpoint="/fe-api/users/"
								toOption={(o) => ({ value: String(o.id), label: labelOf(usersDef, o) })}
							/>
						</div>
						<button type="submit" class="btn-primary" disabled={toAdd.length === 0}>{m.add_member()}</button>
					</form>
				{/if}
			</section>
		{/if}
	</DetailView>
{/key}

{#if step}
	<ModalFrame bind:open={stepOpen} title={step.label()} description={step.note?.() ?? step.confirm?.()}>
		<form
			method="POST"
			action="?/workflow"
			class="flex flex-col gap-4"
			{@attach fromAction(enhance, () => () => {
				stepBusy = true;
				stepError = null;
				return async ({ result, update }) => {
					stepBusy = false;
					if (result.type === 'success') {
						stepOpen = false;
						toast.success(m.updated());
					} else if (result.type === 'failure') {
						stepError = String((result.data as Record<string, unknown>)?.actionError ?? m.error_403_body());
						return;
					}
					await update();
				};
			})}
		>
			{#if stepError}<ErrorBanner messages={stepError} />{/if}
			<input type="hidden" name="action" value={stepName} />
			{#if step.note}
				<TextArea name="justification" label={m.f_justification()} maxlength={5000} required />
			{/if}
			<div class="flex justify-end gap-2">
				<button type="button" class="btn-secondary" onclick={() => (stepOpen = false)}>{m.cancel()}</button>
				<button type="submit" class="btn-primary" disabled={stepBusy}>
					{stepBusy ? m.saving() : step.label()}
				</button>
			</div>
		</form>
	</ModalFrame>
{/if}

{#snippet timelineSection()}
	<section aria-labelledby="timeline-heading" class="card">
		<h2 id="timeline-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
			{m.timeline_title()}
		</h2>
		{#if data.timelineFailed}
			<div class="p-4">
				<ErrorBanner messages={m.load_failed()} onretry={() => goto(page.url.href, { refreshAll: true })} />
			</div>
		{:else if data.timeline.length}
			<div class="relative overflow-x-auto">
				<table class="w-full text-left text-sm">
					<thead class="border-b border-border bg-page text-text-muted">
						<tr>
							<th scope="col" class="h-10 px-4 font-medium">{m.timeline_when()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.timeline_type()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.timeline_entry()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.timeline_author()}</th>
						</tr>
					</thead>
					<tbody>
						{#each data.timeline as row (row.id)}
							<tr class="border-b border-border align-top last:border-0">
								<td class="px-4 py-3 whitespace-nowrap text-text">{formatDate(row.timestamp)}</td>
								<td class="px-4 py-3 text-text">
									{(data.choices['timeline-entries/entry_type'] ?? []).find(
										(c) => String(c.value) === String(row.entry_type)
									)?.label ?? String(row.entry_type)}
								</td>
								<td class="px-4 py-3 text-text">
									<p class="font-medium">{row.entry}</p>
									{#if row.observation}
										<p class="mt-1 break-words whitespace-pre-line text-text-muted">{row.observation}</p>
									{/if}
								</td>
								<td class="px-4 py-3 text-text">{(row.author as Ref | null)?.str ?? m.timeline_system()}</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		{:else}
			<EmptyState
				title={m.empty_title({ name: m.timeline_title().toLowerCase() })}
				body={objRights.change ? m.timeline_empty() : m.empty_cannot_add()}
			/>
		{/if}
		{#if objRights.change}
			<form
				bind:this={entryForm}
				method="POST"
				action="?/timeline"
				class="flex flex-col gap-4 border-t border-border p-4"
				{@attach fromAction(enhance, () => () => async ({ result, update }) => {
					if (result.type === 'success') {
						toast.success(m.timeline_added());
						entryForm?.reset();
					}
					await update({ reset: false });
				})}
			>
				<h3 class="text-sm font-semibold text-text">{m.timeline_add()}</h3>
				<div class="grid gap-4 sm:grid-cols-[12rem_1fr]">
					<Select
						name="entry_type"
						label={m.timeline_type()}
						value="observation"
						options={entryTypes}
						errors={timelineErrors?.entry_type}
					/>
					<TextField
						name="entry"
						label={m.timeline_entry()}
						maxlength={300}
						required
						errors={timelineErrors?.entry}
					/>
				</div>
				<TextArea
					name="observation"
					label={m.f_observation()}
					hint={m.timeline_observation_hint()}
					errors={timelineErrors?.observation}
				/>
				<div class="flex justify-end">
					<button type="submit" class="btn-primary">{m.timeline_add()}</button>
				</div>
			</form>
		{/if}
	</section>
{/snippet}

{#snippet requestSection()}
	<section aria-labelledby="requests-heading" class="card">
		<div class="border-b border-border px-4 py-3">
			<h2 id="requests-heading" class="text-base font-semibold text-text">{m.er_title()}</h2>
			<p class="mt-1 text-sm text-text-muted">{m.er_hint()}</p>
		</div>
		{#if form && 'requestLink' in form && form.requestLink}
			<div role="status" class="border-b border-border p-4">
				<h3 class="text-sm font-semibold text-text">{m.er_link_once()}</h3>
				<p class="mt-1 text-sm text-text-muted">
					{form.requestEmailed ? m.er_emailed({ email: String(form.email) }) : m.er_send_yourself()}
				</p>
				<div class="mt-3 flex gap-2">
					<input class="input font-mono" readonly value={form.requestLink} aria-label={m.er_link_once()} />
					<button type="button" class="btn-secondary" onclick={() => copyLink(String(form.requestLink))}>
						{linkCopied ? m.copied() : m.copy()}
					</button>
				</div>
			</div>
		{/if}
		{#if data.requests.length}
			<div class="relative overflow-x-auto">
				<table class="w-full text-left text-sm">
					<thead class="border-b border-border bg-page text-text-muted">
						<tr>
							<th scope="col" class="h-10 px-4 font-medium">{m.er_recipient()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.f_status()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.er_files()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.er_expires()}</th>
							<th scope="col" class="h-10 px-4 text-right font-medium">
								<span class="sr-only">{m.actions()}</span>
							</th>
						</tr>
					</thead>
					<tbody>
						{#each data.requests as req (req.id)}
							<tr class="border-b border-border last:border-0">
								<td class="h-11 px-4 text-text">
									{req.recipient_email || m.none()}
									{#if req.note}<span class="block text-text-muted">{req.note}</span>{/if}
								</td>
								<td class="h-11 px-4">
									<StatusBadge
										value={String(req.state)}
										label={REQUEST_STATE[String(req.state)]?.() ?? String(req.state)}
									/>
								</td>
								<td class="h-11 px-4 text-text">{req.uploads_count} / {req.max_uploads}</td>
								<td class="h-11 px-4 text-text">{formatDate(req.expires_at)}</td>
								<td class="h-11 px-4 text-right">
									{#if req.state === 'open'}
										<form
											method="POST"
											action="?/revokeLink"
											{@attach fromAction(enhance, () => done(m.er_revoked()))}
										>
											<input type="hidden" name="id" value={req.id} />
											<button type="submit" class="btn-ghost h-8 text-danger-text hover:text-danger-text">
												{m.er_revoke()}
											</button>
										</form>
									{/if}
								</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		{/if}
		<form
			method="POST"
			action="?/requestLink"
			novalidate
			class="flex flex-col gap-4 border-t border-border p-4"
			{@attach fromAction(enhance, () => () => {
				requestBusy = true;
				linkCopied = false;
				return async ({ update }) => {
					requestBusy = false;
					await update();
				};
			})}
		>
			<h3 class="text-sm font-semibold text-text">{m.er_new()}</h3>
			{#if form && 'requestError' in form && form.requestError}<ErrorBanner
					messages={String(form.requestError)}
				/>{/if}
			<div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
				<TextField
					name="recipient_email"
					type="email"
					label={m.er_recipient_email()}
					hint={m.er_recipient_hint()}
					maxlength={254}
					errors={requestErrors.recipient_email}
				/>
				<div class="grid grid-cols-2 gap-4">
					<Select
						name="days"
						label={m.er_valid_for()}
						options={DAY_OPTIONS}
						value="7"
						errors={requestErrors.days}
					/>
					<NumberField
						name="max_uploads"
						label={m.er_max_files()}
						min={1}
						max={20}
						value={5}
						errors={requestErrors.max_uploads}
					/>
				</div>
			</div>
			<TextArea
				name="note"
				label={m.er_note()}
				hint={m.er_note_hint()}
				maxlength={2000}
				errors={requestErrors.note}
			/>
			<div class="flex justify-end">
				<button type="submit" class="btn-primary" disabled={requestBusy}>
					{requestBusy ? m.saving() : m.er_create()}
				</button>
			</div>
		</form>
	</section>
{/snippet}

{#snippet revisionTable()}
	<section aria-labelledby="revisions-heading" class="card">
		<h2 id="revisions-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
			{m.evidence_revisions()}
		</h2>
		{#if data.revisionsFailed}
			<div class="p-4">
				<ErrorBanner messages={m.load_failed()} onretry={() => goto(page.url.href, { refreshAll: true })} />
			</div>
		{:else if data.revisions.length}
			<div class="relative overflow-x-auto">
				<table class="w-full text-left text-sm">
					<thead class="border-b border-border bg-page text-text-muted">
						<tr>
							<th scope="col" class="h-10 px-4 font-medium">{m.evidence_version()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.evidence_content()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.evidence_size()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.f_observation()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.f_created_at()}</th>
						</tr>
					</thead>
					<tbody>
						{#each data.revisions as rev (rev.id)}
							<tr class="border-b border-border align-top last:border-0">
								<td class="px-4 py-3 text-text">v{rev.version}</td>
								<td class="px-4 py-3 text-text">
									<div class="flex flex-col gap-1">
										{#if rev.has_attachment}
											<a
												class="link"
												href="/fe-api/evidence-revisions/{rev.id}/attachment/"
												download
												aria-label="{m.evidence_download()} {rev.filename} (v{rev.version})"
											>
												{rev.filename}
											</a>
										{/if}
										{#if rev.link}
											<a class="link" href={String(rev.link)} target="_blank" rel="noopener noreferrer">
												{m.evidence_open_link()}
											</a>
										{/if}
									</div>
								</td>
								<td class="px-4 py-3 text-text">{rev.has_attachment ? formatBytes(rev.size) : m.none()}</td>
								<td class="px-4 py-3 break-words whitespace-pre-line text-text">
									{rev.observation || m.none()}
									{#if rev.submitted_by}
										<span class="block text-text-muted">
											{m.er_sent_by({ who: String(rev.submitted_by) })}
										</span>
									{/if}
								</td>
								<td class="px-4 py-3 text-text">{formatDate(rev.created_at)}</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		{:else}
			<EmptyState
				title={m.empty_title({ name: m.evidence_revisions().toLowerCase() })}
				body={objRights.add_revision ? m.evidence_revisions_empty() : m.empty_cannot_add()}
			/>
		{/if}
		{#if objRights.add_revision}
			<div class="border-t border-border p-4">
				<h3 class="text-sm font-semibold text-text">{m.evidence_add_revision()}</h3>
				<p class="mt-1 mb-4 text-sm text-text-muted">{m.evidence_add_revision_hint()}</p>
				<EvidenceUploadForm
					action="?/revision"
					errors={form && 'uploadErrors' in form ? form.uploadErrors : null}
					submitLabel={m.evidence_upload_submit()}
				/>
			</div>
		{/if}
	</section>
{/snippet}

{#snippet relatedTable(rel: RelatedDef, loaded: { rows: ApiObject[]; failed: boolean } | undefined)}
	<section aria-labelledby="related-{rel.id}-heading" class="card">
		<h2
			id="related-{rel.id}-heading"
			class="border-b border-border px-4 py-3 text-base font-semibold text-text"
		>
			{rel.title()}
		</h2>
		{#if loaded?.failed}
			<div class="p-4">
				<ErrorBanner messages={m.load_failed()} onretry={() => goto(page.url.href, { refreshAll: true })} />
			</div>
		{:else if loaded?.rows.length}
			<div class="relative overflow-x-auto">
				<table class="w-full text-left text-sm">
					<thead class="border-b border-border bg-page text-text-muted">
						<tr>
							{#each rel.columns as col (col.field)}
								<th scope="col" class="h-10 px-4 font-medium">{col.label()}</th>
							{/each}
						</tr>
					</thead>
					<tbody>
						{#each loaded.rows as row (row.id)}
							<tr class="border-b border-border last:border-0 hover:bg-page">
								{#each rel.columns as col, i (col.field)}
									<td class="h-11 px-4 text-text">
										{#if i === 0}
											<a class="link font-medium" href="{rel.href}/{row.id}">
												{formatValue(col, row[col.field], data.choices)}
											</a>
										{:else}
											{formatValue(col, row[col.field], data.choices)}
										{/if}
									</td>
								{/each}
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		{:else}
			<EmptyState title={m.empty_title({ name: rel.title().toLowerCase() })} body={rel.empty()} />
		{/if}
	</section>
{/snippet}

{#if data.urlModel === 'users' && data.user.is_admin && !isSelf}
	<form
		method="POST"
		action="?/resetTwoFactor"
		class="hidden"
		bind:this={resetForm}
		{@attach fromAction(enhance, () => () => {
			resetBusy = true;
			resetError = null;
			return async ({ result, update }) => {
				resetBusy = false;
				if (result.type === 'success') {
					resetOpen = false;
					toast.success(m.tf_reset_done());
				} else if (result.type === 'failure') {
					const body = result.data as Record<string, unknown> | undefined;
					resetError = String(body?.actionError ?? m.error_403_body());
					return;
				}
				await update();
			};
		})}
	></form>
	<ConfirmModal
		bind:open={resetOpen}
		title={m.tf_reset_title({ name: String(data.obj.email ?? '') })}
		body={m.tf_reset_body()}
		confirmLabel={m.tf_reset()}
		busy={resetBusy}
		error={resetError}
		onconfirm={() => resetForm?.requestSubmit()}
	/>
{/if}

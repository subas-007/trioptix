<script lang="ts">
	import { untrack } from 'svelte';
	import { fromAction } from 'svelte/attachments';
	import ArrowDown from '@lucide/svelte/icons/arrow-down';
	import ArrowUp from '@lucide/svelte/icons/arrow-up';
	import IndentDecrease from '@lucide/svelte/icons/indent-decrease';
	import IndentIncrease from '@lucide/svelte/icons/indent-increase';
	import ListPlus from '@lucide/svelte/icons/list-plus';
	import Plus from '@lucide/svelte/icons/plus';
	import Trash from '@lucide/svelte/icons/trash-2';
	import { enhance } from '$app/forms';
	import { beforeNavigate } from '$app/navigation';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import StatusBadge from '#lib/components/StatusBadge.svelte';
	import TextArea from '#lib/components/fields/TextArea.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import {
		addAfter,
		addChild,
		compact,
		defaultMatrix,
		indent,
		move,
		nextUrn,
		objectUrn,
		outdent,
		remove,
		withDepth,
		type DraftContent,
		type DraftFramework,
		type DraftNode,
		type DraftObject
	} from '#lib/utils/libraryDraft.ts';

	/**
	 * R3-6 library builder: a draft library, written here and published as the next version of its
	 * library. What it publishes is the file the Export gives; the upload's checks decide.
	 */
	let { data, form } = $props();

	const clone = () => structuredClone($state.snapshot(data.draft.content)) as DraftContent;
	let doc = $state<DraftContent>(untrack(clone));
	let saved = $state(untrack(() => JSON.stringify(compact(data.draft.content))));
	$effect(() => {
		void data.draft;
		untrack(() => {
			doc = clone();
			saved = JSON.stringify(compact(data.draft.content));
		});
	});
	const content = $derived(JSON.stringify(compact($state.snapshot(doc))));
	const dirty = $derived(content !== saved);
	let submitting = $state(false);
	let open = $state<string | null>(null);
	const errors = $derived((form?.errors ?? null) as string[] | null);

	beforeNavigate((nav) => {
		if (dirty && !submitting && !confirm(m.fc_leave_unsaved())) nav.cancel();
	});

	/** The framework, created on first use so a copy without one can still get requirements. */
	function framework(): DraftFramework {
		doc.objects.framework ??= {
			urn: doc.urn.replace(':risk:library:', ':risk:framework:'),
			ref_id: doc.ref_id,
			name: doc.name,
			requirement_nodes: []
		};
		return doc.objects.framework;
	}
	const fw = $derived(doc.objects.framework);
	const nodes = $derived(doc.objects.framework?.requirement_nodes ?? []);
	const rows = $derived(withDepth(nodes));
	const groups = $derived(doc.objects.framework?.implementation_groups_definition ?? []);
	const controls = $derived(doc.objects.reference_controls ?? []);
	const threats = $derived(doc.objects.threats ?? []);
	const matrix = $derived(doc.objects.risk_matrix?.[0] ?? null);

	function setNodes(next: DraftNode[]) {
		framework().requirement_nodes = next;
	}
	const blankNode = (): DraftNode => ({ urn: nextUrn(framework().urn, nodes), assessable: true, name: '' });
	function addTop() {
		const node = blankNode();
		setNodes(addChild(nodes, null, node));
		open = node.urn;
	}
	function addUnder(urn: string) {
		const node = blankNode();
		setNodes(addChild(nodes, urn, node));
		open = node.urn;
	}
	function addNext(urn: string) {
		const node = blankNode();
		setNodes(addAfter(nodes, urn, node));
		open = node.urn;
	}
	function drop(node: DraftNode) {
		const label = node.ref_id || node.name || node.urn;
		if (confirm(m.lb_remove_node_confirm({ name: label }))) setNodes(remove(nodes, node.urn));
	}
	function toggleIn(
		node: DraftNode,
		key: 'implementation_groups' | 'reference_controls' | 'threats',
		value: string,
		on: boolean
	) {
		const list = node[key] ?? [];
		node[key] = on ? [...list, value] : list.filter((v) => v !== value);
		if (!node[key]?.length) delete node[key];
	}

	function addGroup() {
		const f = framework();
		f.implementation_groups_definition = [...groups, { ref_id: `G${groups.length + 1}`, name: '' }];
	}
	function removeGroup(i: number) {
		const gone = groups[i]!.ref_id;
		framework().implementation_groups_definition = groups.filter((_, j) => j !== i);
		for (const n of nodes)
			if (n.implementation_groups?.includes(gone)) toggleIn(n, 'implementation_groups', gone, false);
	}
	function addObject(kind: 'reference_controls' | 'threats') {
		const list = (doc.objects[kind] ?? []) as DraftObject[];
		const key = `${kind === 'threats' ? 'T' : 'RC'}${list.length + 1}`;
		const urnKind = kind === 'threats' ? 'threat' : 'reference_control';
		let urn = objectUrn(doc.urn, urnKind, key);
		for (let i = 2; list.some((o) => o.urn === urn); i += 1) urn = objectUrn(doc.urn, urnKind, `${key}-${i}`);
		doc.objects[kind] = [...list, { urn, ref_id: key, name: '' }];
	}
	function removeObject(kind: 'reference_controls' | 'threats', i: number) {
		const list = (doc.objects[kind] ?? []) as DraftObject[];
		const gone = list[i]!.urn;
		doc.objects[kind] = list.filter((_, j) => j !== i);
		if (!(doc.objects[kind] as DraftObject[]).length) delete doc.objects[kind];
		for (const n of nodes) if (n[kind]?.includes(gone)) toggleIn(n, kind, gone, false);
	}
	function setMatrix(size: string) {
		if (size === '') delete doc.objects.risk_matrix;
		else
			doc.objects.risk_matrix = [
				defaultMatrix(doc.urn, m.lb_matrix_default_name({ name: doc.name }), Number(size) as 3 | 4 | 5)
			];
	}

	const onSave: NonNullable<Parameters<typeof enhance>[1]> = () => {
		submitting = true;
		return async ({ result, update }) => {
			await update({ reset: false });
			submitting = false;
			if (result.type === 'success') toast.success(m.lb_saved());
		};
	};
	const onPublish: NonNullable<Parameters<typeof enhance>[1]> = () => {
		submitting = true;
		return async ({ result, update }) => {
			await update({ reset: false });
			submitting = false;
			if (result.type === 'success')
				toast.success(m.lb_published({ version: Number(result.data?.published ?? 0) }));
		};
	};
	const onDelete: NonNullable<Parameters<typeof enhance>[1]> = ({ cancel }) => {
		if (!confirm(m.delete_title({ name: data.draft.name }))) {
			cancel();
			return;
		}
		submitting = true;
		return async ({ update }) => {
			await update();
			submitting = false;
		};
	};
</script>

<div class="flex max-w-6xl flex-col gap-4">
	<section class="card flex flex-wrap items-start gap-4 p-4" aria-label={m.lb_status()}>
		<div class="min-w-56 flex-1">
			<p class="font-mono text-xs text-text-muted">{doc.urn}</p>
			<p class="mt-1 flex flex-wrap items-center gap-2 text-sm text-text">
				<StatusBadge
					value={data.draft.errors.length ? 'pending' : 'ok'}
					label={data.draft.errors.length ? m.lb_problems({ count: data.draft.errors.length }) : m.lb_ready()}
				/>
				{#if data.draft.next_version}
					<span class="text-text-muted">{m.lb_next_version({ version: data.draft.next_version })}</span>
				{/if}
				{#if data.draft.based_on}
					<span class="text-text-muted">· {m.lb_based_on({ name: data.draft.based_on.str })}</span>
				{/if}
			</p>
		</div>
		<a class="btn-secondary" href="/fe-api/library-drafts/{data.draft.id}/export/yaml/" download>
			{m.lb_export()}
		</a>
		{#if data.canPublish}
			<form method="POST" action="?/publish" {@attach fromAction(enhance, () => onPublish)}>
				<button
					type="submit"
					class="btn-primary"
					disabled={submitting || dirty || data.draft.errors.length > 0}
					title={dirty ? m.lb_save_first() : data.draft.errors.length ? m.lb_fix_first() : undefined}
				>
					{m.lb_publish()}
				</button>
			</form>
		{/if}
	</section>

	{#if form?.published}
		<section role="status" class="card border-primary p-4">
			<p class="text-sm text-text">
				{form.loaded
					? m.lb_published_loaded({ version: Number(form.published) })
					: m.lb_published_new({ version: Number(form.published) })}
				<a class="link" href="/libraries">{m.nav_libraries()}</a>
			</p>
		</section>
	{/if}
	{#if errors}<ErrorBanner messages={errors} />{/if}
	{#if data.draft.errors.length && !dirty}
		<section class="card p-4" aria-labelledby="lb-problems">
			<h2 id="lb-problems" class="text-base font-semibold text-text">{m.lb_problems_title()}</h2>
			<ul
				class="mt-2 flex list-disc flex-col gap-1 pl-5 text-sm text-danger-text"
				data-testid="draft-problems"
			>
				{#each data.draft.errors as e (e)}<li>{e}</li>{/each}
			</ul>
		</section>
	{/if}

	<section class="card" aria-labelledby="lb-about">
		<h2 id="lb-about" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
			{m.lb_about()}
		</h2>
		<div class="grid gap-4 p-4 sm:grid-cols-2">
			<TextField
				name="lib_name"
				label={m.lb_library_name()}
				required
				bind:value={() => doc.name ?? '', (v) => (doc.name = v)}
			/>
			<TextField
				name="lib_ref"
				label={m.f_ref_id()}
				required
				class="font-mono"
				bind:value={() => doc.ref_id ?? '', (v) => (doc.ref_id = v)}
			/>
			<TextField
				name="lib_provider"
				label={m.f_provider()}
				bind:value={() => doc.provider ?? '', (v) => (doc.provider = v)}
			/>
			<TextField
				name="lib_copyright"
				label={m.lb_copyright()}
				hint={m.lb_copyright_hint()}
				bind:value={() => doc.copyright ?? '', (v) => (doc.copyright = v)}
			/>
			<div class="sm:col-span-2">
				<TextArea
					name="lib_description"
					label={m.f_description()}
					rows={2}
					bind:value={() => doc.description ?? '', (v) => (doc.description = v)}
				/>
			</div>
			{#if doc.objects.framework}
				<TextField
					name="fw_name"
					label={m.lb_framework_name()}
					required
					bind:value={() => fw?.name ?? '', (v) => (framework().name = v)}
				/>
				<TextField
					name="fw_ref"
					label={m.lb_framework_ref()}
					class="font-mono"
					bind:value={() => fw?.ref_id ?? '', (v) => (framework().ref_id = v)}
				/>
			{/if}
		</div>
	</section>

	<section class="card" aria-labelledby="lb-tree">
		<div class="flex items-center gap-3 border-b border-border px-4 py-3">
			<h2 id="lb-tree" class="flex-1 text-base font-semibold text-text">
				{m.lb_requirements({ count: nodes.length })}
			</h2>
			<button type="button" class="btn-secondary" onclick={addTop}>
				<Plus aria-hidden="true" class="size-4" />{m.lb_add_top()}
			</button>
		</div>
		{#if rows.length}
			<ol class="divide-y divide-border" data-testid="draft-tree">
				{#each rows as { node, depth } (node.urn)}
					{@render nodeRow(node, depth)}
				{/each}
			</ol>
		{:else}
			<p class="px-4 py-6 text-sm text-text-muted">{m.lb_no_requirements()}</p>
		{/if}
	</section>

	<div class="grid items-start gap-4 lg:grid-cols-2">
		{@render objectList('reference_controls', m.lb_controls(), controls)}
		{@render objectList('threats', m.lb_threats(), threats)}
	</div>

	<div class="grid items-start gap-4 lg:grid-cols-2">
		<section class="card" aria-labelledby="lb-groups">
			<div class="flex items-center gap-3 border-b border-border px-4 py-3">
				<h2 id="lb-groups" class="flex-1 text-base font-semibold text-text">{m.lb_groups()}</h2>
				<button type="button" class="btn-secondary" onclick={addGroup}>
					<Plus aria-hidden="true" class="size-4" />{m.lb_add_group()}
				</button>
			</div>
			<div class="flex flex-col gap-2 p-4">
				<p class="hint">{m.lb_groups_hint()}</p>
				{#each groups as g, i (i)}
					<div class="flex items-end gap-2">
						<div class="w-28">
							<label class="label" for="grp-ref-{i}">{m.f_ref_id()}</label>
							<input id="grp-ref-{i}" class="input font-mono" bind:value={g.ref_id} />
						</div>
						<div class="flex-1">
							<label class="label" for="grp-name-{i}">{m.f_name()}</label>
							<input id="grp-name-{i}" class="input" bind:value={g.name} />
						</div>
						<button
							type="button"
							class="btn-ghost mb-0.5 h-9"
							aria-label={m.lb_remove({ name: g.ref_id })}
							title={m.lb_remove({ name: g.ref_id })}
							onclick={() => removeGroup(i)}
						>
							<Trash aria-hidden="true" class="size-4" />
						</button>
					</div>
				{/each}
			</div>
		</section>

		<section class="card" aria-labelledby="lb-matrix">
			<h2 id="lb-matrix" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
				{m.lb_matrix()}
			</h2>
			<div class="flex flex-col gap-3 p-4">
				<div>
					<label class="label" for="lb-matrix-size">{m.lb_matrix_size()}</label>
					<select
						id="lb-matrix-size"
						class="input"
						value={matrix ? String(matrix.probability.length) : ''}
						onchange={(e) => setMatrix(e.currentTarget.value)}
					>
						<option value="">{m.lb_matrix_none()}</option>
						<option value="3">3 × 3</option>
						<option value="4">4 × 4</option>
						<option value="5">5 × 5</option>
					</select>
					<p class="hint">{m.lb_matrix_hint()}</p>
				</div>
				{#if matrix}
					<TextField
						name="matrix_name"
						label={m.f_name()}
						bind:value={() => matrix.name ?? '', (v) => (matrix.name = v)}
					/>
					<div class="grid gap-3 sm:grid-cols-3">
						{@render scale(m.lb_probability(), matrix.probability, 'p')}
						{@render scale(m.lb_impact(), matrix.impact, 'i')}
						{@render scale(m.lb_risk(), matrix.risk, 'r')}
					</div>
				{/if}
			</div>
		</section>
	</div>

	<section class="card flex flex-wrap items-center gap-4 p-4" aria-labelledby="lb-delete">
		<div class="flex-1">
			<h2 id="lb-delete" class="text-base font-semibold text-text">{m.lb_delete_title()}</h2>
			<p class="hint">{m.lb_delete_hint()}</p>
		</div>
		<form method="POST" action="?/delete" {@attach fromAction(enhance, () => onDelete)}>
			<button type="submit" class="btn-danger">
				<Trash aria-hidden="true" class="size-4" />{m.action_delete()}
			</button>
		</form>
	</section>

	<form
		method="POST"
		action="?/save"
		class={[
			'sticky bottom-0 z-20 flex items-center justify-end gap-2 rounded-lg border border-border bg-surface/95 px-4 py-3 shadow-[0_-2px_8px_rgb(12_26_58/0.06)] backdrop-blur',
			!dirty && 'opacity-80'
		]}
		{@attach fromAction(enhance, () => onSave)}
	>
		<input type="hidden" name="content" value={content} />
		<input type="hidden" name="name" value={doc.name} />
		<p class="mr-auto text-sm text-text-muted" role="status">{dirty ? m.fc_unsaved() : m.fc_all_saved()}</p>
		<button
			type="button"
			class="btn-secondary"
			disabled={!dirty || submitting}
			onclick={() => (doc = clone())}
		>
			{m.fc_discard()}
		</button>
		<button type="submit" class="btn-primary" disabled={!dirty || submitting}>
			{submitting ? m.saving() : m.save()}
		</button>
	</form>
</div>

{#snippet nodeRow(node: DraftNode, depth: number)}
	{const label = $derived(node.ref_id || node.name || m.lb_untitled())}
	<li class="px-4 py-2" style:padding-inline-start="{(depth - 1) * 1.5 + 1}rem">
		<div class="flex flex-wrap items-center gap-2">
			<label class="sr-only" for="ref-{node.urn}">{m.f_ref_id()}</label>
			<input
				id="ref-{node.urn}"
				class="input h-9 w-24 font-mono"
				placeholder={m.f_ref_id()}
				bind:value={node.ref_id}
			/>
			<label class="sr-only" for="name-{node.urn}">{m.f_name()}</label>
			<input
				id="name-{node.urn}"
				class="input h-9 min-w-48 flex-1"
				placeholder={m.f_name()}
				bind:value={node.name}
			/>
			<label class="inline-flex items-center gap-2 text-sm text-text">
				<input type="checkbox" class="size-4 accent-primary" bind:checked={node.assessable} />
				{m.lb_assessable()}
			</label>
			<button
				type="button"
				class="btn-ghost h-8"
				aria-expanded={open === node.urn}
				onclick={() => (open = open === node.urn ? null : node.urn)}
			>
				{m.lb_details()}<span class="sr-only"> {label}</span>
			</button>
			{@render tool(m.lb_move_up({ name: label }), ArrowUp, () => setNodes(move(nodes, node.urn, -1)))}
			{@render tool(m.lb_move_down({ name: label }), ArrowDown, () => setNodes(move(nodes, node.urn, 1)))}
			{@render tool(m.lb_indent({ name: label }), IndentIncrease, () => setNodes(indent(nodes, node.urn)))}
			{@render tool(m.lb_outdent({ name: label }), IndentDecrease, () => setNodes(outdent(nodes, node.urn)))}
			{@render tool(m.lb_add_child({ name: label }), ListPlus, () => addUnder(node.urn))}
			{@render tool(m.lb_add_after({ name: label }), Plus, () => addNext(node.urn))}
			{@render tool(m.lb_remove({ name: label }), Trash, () => drop(node))}
		</div>
		{#if open === node.urn}
			<div class="mt-2 flex flex-col gap-3 rounded-md bg-page p-3">
				<TextArea
					name="desc-{node.urn}"
					label={m.f_description()}
					rows={2}
					bind:value={() => node.description ?? '', (v) => (node.description = v)}
				/>
				{#if groups.length}
					{@render picks(
						m.lb_groups(),
						groups.map((g) => ({ value: g.ref_id, label: `${g.ref_id} ${g.name}` })),
						node,
						'implementation_groups'
					)}
				{/if}
				{#if controls.length}
					{@render picks(
						m.lb_controls(),
						controls.map((c) => ({ value: c.urn, label: `${c.ref_id ?? ''} ${c.name}` })),
						node,
						'reference_controls'
					)}
				{/if}
				{#if threats.length}
					{@render picks(
						m.lb_threats(),
						threats.map((t) => ({ value: t.urn, label: `${t.ref_id ?? ''} ${t.name}` })),
						node,
						'threats'
					)}
				{/if}
				<p class="font-mono text-xs text-text-muted">{node.urn}</p>
			</div>
		{/if}
	</li>
{/snippet}

{#snippet tool(label: string, Icon: typeof Plus, onclick: () => void)}
	<button type="button" class="btn-ghost h-8 px-2" aria-label={label} title={label} {onclick}>
		<Icon aria-hidden="true" class="size-4" />
	</button>
{/snippet}

{#snippet picks(
	legend: string,
	options: { value: string; label: string }[],
	node: DraftNode,
	key: 'implementation_groups' | 'reference_controls' | 'threats'
)}
	<fieldset>
		<legend class="label">{legend}</legend>
		<div class="flex flex-wrap gap-x-4 gap-y-2">
			{#each options as o (o.value)}
				<label class="inline-flex items-center gap-2 text-sm text-text">
					<input
						type="checkbox"
						class="size-4 accent-primary"
						checked={node[key]?.includes(o.value) ?? false}
						onchange={(e) => toggleIn(node, key, o.value, e.currentTarget.checked)}
					/>
					{o.label}
				</label>
			{/each}
		</div>
	</fieldset>
{/snippet}

{#snippet objectList(kind: 'reference_controls' | 'threats', title: string, list: DraftObject[])}
	<section class="card" aria-labelledby="lb-{kind}">
		<div class="flex items-center gap-3 border-b border-border px-4 py-3">
			<h2 id="lb-{kind}" class="flex-1 text-base font-semibold text-text">{title}</h2>
			<button type="button" class="btn-secondary" onclick={() => addObject(kind)}>
				<Plus aria-hidden="true" class="size-4" />{kind === 'threats'
					? m.lb_add_threat()
					: m.lb_add_control()}
			</button>
		</div>
		<div class="flex flex-col gap-3 p-4">
			{#each list as o, i (o.urn)}
				<div class="flex items-end gap-2">
					<div class="w-28">
						<label class="label" for="{kind}-ref-{i}">{m.f_ref_id()}</label>
						<input id="{kind}-ref-{i}" class="input font-mono" bind:value={o.ref_id} />
					</div>
					<div class="flex-1">
						<label class="label" for="{kind}-name-{i}">{m.f_name()}</label>
						<input id="{kind}-name-{i}" class="input" required bind:value={o.name} />
					</div>
					<button
						type="button"
						class="btn-ghost mb-0.5 h-9"
						aria-label={m.lb_remove({ name: o.ref_id || o.name })}
						title={m.lb_remove({ name: o.ref_id || o.name })}
						onclick={() => removeObject(kind, i)}
					>
						<Trash aria-hidden="true" class="size-4" />
					</button>
				</div>
			{:else}
				<p class="text-sm text-text-muted">{m.lb_none_yet()}</p>
			{/each}
		</div>
	</section>
{/snippet}

{#snippet scale(title: string, items: { id: number; name: string }[], key: string)}
	<fieldset class="flex flex-col gap-2">
		<legend class="label">{title}</legend>
		{#each items as item (item.id)}
			<label class="sr-only" for="sc-{key}-{item.id}">{title} {item.id + 1}</label>
			<input id="sc-{key}-{item.id}" class="input h-9" bind:value={item.name} />
		{/each}
	</fieldset>
{/snippet}

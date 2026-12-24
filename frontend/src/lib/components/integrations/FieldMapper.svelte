<script lang="ts">
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import Plus from '@lucide/svelte/icons/plus';
	import Trash from '@lucide/svelte/icons/trash-2';
	import WandSparkles from '@lucide/svelte/icons/wand-sparkles';
	import { m } from '#lib/paraglide/messages.js';
	import {
		autoMap,
		sampleText,
		TRANSFORMS,
		type Rule,
		type TargetField,
		type TestReport
	} from '#lib/utils/integrations.ts';

	/**
	 * Side by side: a key of the API's records on the left, the Trioptix field it fills on the right,
	 * with a transform between. The last dry run supplies the keys to choose from and a sample value.
	 */
	let {
		rules = $bindable(),
		matchOn = $bindable(),
		fields,
		report,
		disabled = false
	}: {
		rules: Rule[];
		matchOn: string;
		fields: TargetField[];
		report: TestReport | null;
		disabled?: boolean;
	} = $props();

	const uid = $props.id();
	const keys = $derived(report?.sample_keys ?? []);
	const mappable = $derived(fields.filter((f) => f.id !== 'folder'));
	const fieldOf = (id: string) => fields.find((f) => f.id === id);
	const check = (rule: Rule) =>
		report?.mapping_check.find((c) => c.source === rule.source && c.target === rule.target);
	const missingRequired = $derived(
		mappable.filter((f) => f.required && !rules.some((r) => r.target === f.id)).map((f) => f.label)
	);
	const TRANSFORM_LABEL: Record<string, () => string> = {
		none: () => m.ih_tf_none(),
		trim: () => m.ih_tf_trim(),
		lowercase: () => m.ih_tf_lowercase(),
		uppercase: () => m.ih_tf_uppercase(),
		number: () => m.ih_tf_number(),
		date: () => m.ih_tf_date(),
		boolean: () => m.ih_tf_boolean(),
		default: () => m.ih_tf_default()
	};
	let announce = $state('');

	function add() {
		rules = [...rules, { source: '', target: '', transform: 'none', default: '' }];
	}
	function remove(i: number) {
		rules = rules.filter((_, j) => j !== i);
	}
	function auto() {
		const before = rules.length;
		rules = autoMap(keys, mappable, rules);
		announce = m.ih_automapped({ count: rules.length - before });
	}
</script>

<div class="flex flex-col gap-3">
	<div class="flex flex-wrap items-center gap-2">
		<p class="hint flex-1">{keys.length ? m.ih_mapper_hint() : m.ih_mapper_no_sample()}</p>
		<button type="button" class="btn-secondary" disabled={disabled || !keys.length} onclick={auto}>
			<WandSparkles aria-hidden="true" class="size-4" />
			{m.ih_automap()}
		</button>
		<button type="button" class="btn-secondary" {disabled} onclick={add}>
			<Plus aria-hidden="true" class="size-4" />
			{m.ih_add_rule()}
		</button>
	</div>
	<p class="sr-only" aria-live="polite">{announce}</p>
	<datalist id="mapper-keys-{uid}">
		{#each keys as key (key)}<option value={key}></option>{/each}
	</datalist>

	{#if rules.length}
		<div class="overflow-x-auto">
			<table class="w-full min-w-[46rem] text-left text-sm">
				<thead class="text-xs text-text-muted">
					<tr class="border-b border-border">
						<th class="py-2 pr-2 font-medium">{m.ih_col_source()}</th>
						<th class="w-6 py-2" aria-hidden="true"></th>
						<th class="py-2 pr-2 font-medium">{m.ih_col_target()}</th>
						<th class="py-2 pr-2 font-medium">{m.ih_col_transform()}</th>
						<th class="py-2 pr-2 font-medium">{m.ih_col_sample()}</th>
						<th class="py-2"><span class="sr-only">{m.action_delete()}</span></th>
					</tr>
				</thead>
				<tbody class="divide-y divide-border">
					{#each rules as rule, i (i)}
						{const c = $derived(check(rule))}
						{const target = $derived(fieldOf(rule.target))}
						<tr class="align-top">
							<td class="py-2 pr-2">
								<label class="sr-only" for="map-src-{uid}-{i}">{m.ih_col_source()} {i + 1}</label>
								<input
									id="map-src-{uid}-{i}"
									class="input font-mono"
									list="mapper-keys-{uid}"
									placeholder="data.items[0].severity"
									bind:value={rule.source}
									{disabled}
								/>
								{#if c && rule.source && !c.found}
									<p class="mt-1 text-xs text-danger-text">{m.ih_key_missing()}</p>
								{/if}
							</td>
							<td class="py-4 text-text-muted" aria-hidden="true"><ArrowRight class="size-4" /></td>
							<td class="py-2 pr-2">
								<label class="sr-only" for="map-tgt-{uid}-{i}">{m.ih_col_target()} {i + 1}</label>
								<select id="map-tgt-{uid}-{i}" class="input" bind:value={rule.target} {disabled}>
									<option value="">{m.ih_choose_field()}</option>
									{#each mappable as f (f.id)}
										<option
											value={f.id}
											disabled={f.id !== rule.target && rules.some((r) => r.target === f.id)}
										>
											{f.label}{f.required ? ' *' : ''}{f.custom ? ` (${m.fc_custom()})` : ''}
										</option>
									{/each}
								</select>
								{#if target?.options}
									<p class="mt-1 text-xs text-text-muted">{m.ih_choice_hint()}</p>
								{/if}
							</td>
							<td class="py-2 pr-2">
								<label class="sr-only" for="map-tf-{uid}-{i}">{m.ih_col_transform()} {i + 1}</label>
								<select id="map-tf-{uid}-{i}" class="input" bind:value={rule.transform} {disabled}>
									{#each TRANSFORMS as t (t)}<option value={t}>{TRANSFORM_LABEL[t]?.() ?? t}</option>{/each}
								</select>
								{#if rule.transform === 'default'}
									<label class="sr-only" for="map-def-{uid}-{i}">{m.ih_default_value()}</label>
									<input
										id="map-def-{uid}-{i}"
										class="input mt-1"
										placeholder={m.ih_default_value()}
										bind:value={rule.default}
										{disabled}
									/>
								{/if}
							</td>
							<td class="py-3 pr-2 font-mono text-xs break-all text-text-muted">
								{c ? sampleText(c.sample) : '—'}
							</td>
							<td class="py-2">
								<button
									type="button"
									class="btn-ghost h-9"
									aria-label={m.ih_remove_rule({ n: i + 1 })}
									title={m.ih_remove_rule({ n: i + 1 })}
									{disabled}
									onclick={() => remove(i)}
								>
									<Trash aria-hidden="true" class="size-4" />
								</button>
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
	{:else}
		<p class="rounded-md border border-dashed border-border px-4 py-6 text-center text-sm text-text-muted">
			{m.ih_no_rules()}
		</p>
	{/if}

	{#if missingRequired.length}
		<p class="text-sm text-danger-text" role="status">
			{m.ih_required_unmapped({ fields: missingRequired.join(', ') })}
		</p>
	{/if}

	<div class="max-w-sm">
		<label class="label" for="map-match-{uid}">{m.ih_match_on()}</label>
		<select id="map-match-{uid}" class="input" bind:value={matchOn} {disabled}>
			{#each mappable as f (f.id)}<option value={f.id}>{f.label}</option>{/each}
		</select>
		<p class="hint">{m.ih_match_on_hint()}</p>
	</div>
</div>

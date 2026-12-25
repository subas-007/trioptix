<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { m } from '#lib/paraglide/messages.js';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import StatusBadge from '#lib/components/StatusBadge.svelte';
	import { formatDate } from '#lib/utils/format.ts';
	import type { ApiObject, Choice, Ref } from '#lib/types.ts';

	/**
	 * The reviewers' verdicts on an assessment (Spec §6.9): audits and risk assessments. Shown once
	 * reviewers are named or a review exists.
	 */
	let {
		reviews,
		failed,
		states,
		hasReviewers,
		emptyBody
	}: {
		reviews: ApiObject[];
		failed: boolean;
		states: Choice[];
		hasReviewers: boolean;
		/** When reviews start, in the assessment's words. */
		emptyBody: string;
	} = $props();

	const stateLabel = (value: unknown) => states.find((s) => s.value === value)?.label ?? String(value);
</script>

{#if reviews.length || failed || hasReviewers}
	<section aria-labelledby="reviews-heading" class="card">
		<h2 id="reviews-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
			{m.rv_title()}
		</h2>
		{#if failed}
			<div class="p-4">
				<ErrorBanner messages={m.load_failed()} onretry={() => goto(page.url.href, { refreshAll: true })} />
			</div>
		{:else if reviews.length}
			<div class="relative overflow-x-auto">
				<table class="w-full text-left text-sm">
					<thead class="border-b border-border bg-page text-text-muted">
						<tr>
							<th scope="col" class="h-10 px-4 font-medium">{m.rv_reviewer()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.f_state()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.f_observation()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.rv_decided()}</th>
						</tr>
					</thead>
					<tbody>
						{#each reviews as review (review.id)}
							<tr class="border-b border-border align-top last:border-0">
								<td class="px-4 py-3 text-text">{(review.reviewer as Ref | null)?.str ?? m.none()}</td>
								<td class="px-4 py-3">
									<StatusBadge value={String(review.state)} label={stateLabel(review.state)} />
								</td>
								<td class="px-4 py-3 break-words whitespace-pre-line text-text">
									{review.observation || m.none()}
								</td>
								<td class="px-4 py-3 whitespace-nowrap text-text">
									{review.decided_at ? formatDate(review.decided_at) : m.none()}
								</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		{:else}
			<EmptyState title={m.empty_title({ name: m.rv_title().toLowerCase() })} body={emptyBody} />
		{/if}
	</section>
{/if}

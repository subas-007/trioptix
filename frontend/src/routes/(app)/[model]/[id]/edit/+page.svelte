<script lang="ts">
	import ModelForm from '#lib/components/ModelForm.svelte';

	let { data } = $props();
</script>

<section class="card max-w-4xl p-6">
	{#key data.urlModel + data.form.id}
		<ModelForm
			urlModel={data.urlModel}
			mode="edit"
			data={data.form}
			action=""
			choices={data.choices}
			refs={data.refs}
			permissionOptions={data.permissionOptions}
			schema={data.schema}
			oncancel={() => history.back()}
		/>
	{/key}
</section>

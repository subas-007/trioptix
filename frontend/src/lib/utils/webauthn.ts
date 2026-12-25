/**
 * R3-1: WebAuthn in the browser. The API sends options as JSON (binary fields in base64url) and
 * takes the answer back the same way; this converts both directions.
 */

export function fromB64url(value: string): ArrayBuffer {
	const base64 = value.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - (value.length % 4)) % 4);
	const binary = atob(base64);
	const bytes = new Uint8Array(binary.length);
	for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
	return bytes.buffer;
}

export function toB64url(buffer: ArrayBuffer | ArrayBufferView | null | undefined): string {
	if (!buffer) return '';
	const bytes =
		buffer instanceof ArrayBuffer
			? new Uint8Array(buffer)
			: new Uint8Array(buffer.buffer, buffer.byteOffset, buffer.byteLength);
	let binary = '';
	for (const byte of bytes) binary += String.fromCharCode(byte);
	return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

interface Descriptor {
	id: string;
	type: string;
	transports?: string[];
}

/** Whether this browser can use security keys at all. */
export function webauthnAvailable(): boolean {
	return typeof window !== 'undefined' && typeof window.PublicKeyCredential === 'function';
}

function descriptors(list: Descriptor[] | undefined): PublicKeyCredentialDescriptor[] | undefined {
	return list?.map((d) => ({
		id: fromB64url(d.id),
		type: 'public-key',
		...(d.transports ? { transports: d.transports as AuthenticatorTransport[] } : {})
	}));
}

/** navigator.credentials.create with options from the API; the answer as plain JSON for it. */
export async function createCredential(options: Record<string, unknown>): Promise<Record<string, unknown>> {
	const o = options as {
		challenge: string;
		user: { id: string; name: string; displayName: string };
		excludeCredentials?: Descriptor[];
	} & Record<string, unknown>;
	const publicKey = {
		...o,
		challenge: fromB64url(o.challenge),
		user: { ...o.user, id: fromB64url(o.user.id) },
		excludeCredentials: descriptors(o.excludeCredentials)
	} as unknown as PublicKeyCredentialCreationOptions;
	const credential = (await navigator.credentials.create({ publicKey })) as PublicKeyCredential | null;
	if (!credential) throw new Error('cancelled');
	const response = credential.response as AuthenticatorAttestationResponse;
	return {
		id: credential.id,
		rawId: toB64url(credential.rawId),
		type: credential.type,
		response: {
			clientDataJSON: toB64url(response.clientDataJSON),
			attestationObject: toB64url(response.attestationObject),
			transports: typeof response.getTransports === 'function' ? response.getTransports() : []
		},
		clientExtensionResults: credential.getClientExtensionResults()
	};
}

/** navigator.credentials.get with options from the API; the answer as plain JSON for it. */
export async function getCredential(options: Record<string, unknown>): Promise<Record<string, unknown>> {
	const o = options as { challenge: string; allowCredentials?: Descriptor[] } & Record<string, unknown>;
	const publicKey = {
		...o,
		challenge: fromB64url(o.challenge),
		allowCredentials: descriptors(o.allowCredentials)
	} as unknown as PublicKeyCredentialRequestOptions;
	const credential = (await navigator.credentials.get({ publicKey })) as PublicKeyCredential | null;
	if (!credential) throw new Error('cancelled');
	const response = credential.response as AuthenticatorAssertionResponse;
	return {
		id: credential.id,
		rawId: toB64url(credential.rawId),
		type: credential.type,
		response: {
			clientDataJSON: toB64url(response.clientDataJSON),
			authenticatorData: toB64url(response.authenticatorData),
			signature: toB64url(response.signature),
			userHandle: response.userHandle ? toB64url(response.userHandle) : null
		},
		clientExtensionResults: credential.getClientExtensionResults()
	};
}

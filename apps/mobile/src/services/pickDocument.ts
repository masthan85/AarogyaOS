import { getDocumentAsync } from 'expo-document-picker';

/** What the server accepts; it also refuses anything over its request limit. */
export const DOCUMENT_TYPES = ['application/pdf', 'image/jpeg', 'image/png'];
export const MAX_DOCUMENT_BYTES = 5 * 1024 * 1024;

export type PickedDocument = { data: Blob; contentType: string; name: string };

/**
 * Lets the person choose a PDF or a photo of a report. Returns null if they cancel. Throws an Error
 * with a plain message when the file is of the wrong kind or too large to send.
 */
export async function pickDocument(): Promise<PickedDocument | null> {
  const result = await getDocumentAsync({ type: DOCUMENT_TYPES, multiple: false, copyToCacheDirectory: true });
  if (result.canceled) return null;
  const asset = result.assets[0];
  if (!asset) return null;
  const contentType = (asset.mimeType ?? '').toLowerCase();
  if (!DOCUMENT_TYPES.includes(contentType)) throw new Error('Choose a PDF, or a JPEG or PNG photo of the report.');
  if ((asset.size ?? 0) > MAX_DOCUMENT_BYTES) throw new Error('The file is larger than 5 MB. Choose a smaller file or a clearer, smaller photo.');
  // On the web the browser hands over the file itself; on a phone it is read from its local address.
  const data = asset.file ?? (await (await fetch(asset.uri)).blob());
  if (data.size > MAX_DOCUMENT_BYTES) throw new Error('The file is larger than 5 MB. Choose a smaller file.');
  return { data, contentType, name: asset.name };
}

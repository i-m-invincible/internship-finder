const MAX_BYTES = 5 * 1024 * 1024;
const MAX_CHARS = 60_000;
const MAX_PAGES = 20;

export async function readResume(file: File): Promise<string> {
  if (file.size > MAX_BYTES) throw new Error('Choose a file smaller than 5 MB.');
  let text: string;
  if (/\.txt$/i.test(file.name) || file.type === 'text/plain') {
    text = await file.text();
  } else if (/\.pdf$/i.test(file.name) || file.type === 'application/pdf') {
    const [pdf, worker] = await Promise.all([
      import('pdfjs-dist'), import('pdfjs-dist/build/pdf.worker.min.mjs?url'),
    ]);
    pdf.GlobalWorkerOptions.workerSrc = worker.default;
    const task = pdf.getDocument({ data: await file.arrayBuffer() });
    try {
      const doc = await task.promise;
      if (doc.numPages > MAX_PAGES) throw new Error('Choose a PDF with 20 pages or fewer.');
      const pages: string[] = [];
      for (let page = 1; page <= doc.numPages; page++) {
        const content = await (await doc.getPage(page)).getTextContent();
        pages.push(content.items.map((item) => 'str' in item ? `${item.str}${item.hasEOL ? '\n' : ' '}` : '').join(''));
      }
      text = pages.join('\n\n');
    } finally {
      await task.destroy();
    }
  } else {
    throw new Error('Choose a PDF or a plain-text (.txt) resume.');
  }
  text = text.trim();
  if (!text) throw new Error('No selectable text was found. Try a text file or a text-based PDF.');
  if (text.length > MAX_CHARS) throw new Error('The resume exceeds 60,000 characters. Upload a shorter version.');
  return text;
}

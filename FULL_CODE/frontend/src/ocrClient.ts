import * as pdfjsLib from "pdfjs-dist";
import pdfWorkerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { createWorker } from "tesseract.js";

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

export async function runBrowserOcr(
  file: File,
  onProgress?: (msg: string) => void
): Promise<string> {
  const name = file.name.toLowerCase();

  if (name.endsWith(".pdf")) {
    onProgress?.("Reading PDF pages...");
    const buf = await file.arrayBuffer();
    const pdf = await pdfjsLib.getDocument({ data: buf }).promise;

    // First attempt digital text extraction in PDF.js
    const textPages: string[] = [];
    for (let i = 1; i <= pdf.numPages; i++) {
      const page = await pdf.getPage(i);
      const content = await page.getTextContent();
      const pageStr = content.items
        .map((it) => ("str" in it ? it.str : ""))
        .join(" ")
        .trim();
      if (pageStr) textPages.push(pageStr);
    }
    const combinedDigital = textPages.join("\n\n").trim();
    if (combinedDigital.length > 40) {
      return combinedDigital;
    }

    // Scanned PDF fallback: render pages to canvas and OCR with Tesseract.js
    const worker = await createWorker("eng", 1, {
      logger: (m) => {
        if (m.status === "recognizing text") {
          onProgress?.(`OCR on scanned PDF (${Math.round((m.progress || 0) * 100)}%)...`);
        }
      },
    });
    try {
      const ocrPages: string[] = [];
      for (let i = 1; i <= pdf.numPages; i++) {
        onProgress?.(`Rendering scanned PDF page ${i} of ${pdf.numPages}...`);
        const page = await pdf.getPage(i);
        const viewport = page.getViewport({ scale: 2.0 });
        const canvas = document.createElement("canvas");
        canvas.width = viewport.width;
        canvas.height = viewport.height;
        const ctx = canvas.getContext("2d");
        if (!ctx) continue;
        await page.render({ canvasContext: ctx, viewport }).promise;
        const { data } = await worker.recognize(canvas);
        if (data.text.trim()) ocrPages.push(data.text.trim());
      }
      return ocrPages.join("\n\n").trim();
    } finally {
      await worker.terminate();
    }
  }

  // Image file OCR via Tesseract.js
  onProgress?.("Initializing local browser OCR engine...");
  const worker = await createWorker("eng", 1, {
    logger: (m) => {
      if (m.status === "recognizing text") {
        onProgress?.(`Recognizing text (${Math.round((m.progress || 0) * 100)}%)...`);
      }
    },
  });
  try {
    const { data } = await worker.recognize(file);
    return data.text.trim();
  } finally {
    await worker.terminate();
  }
}

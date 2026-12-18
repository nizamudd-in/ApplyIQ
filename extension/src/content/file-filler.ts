export interface FileAttachmentPayload {
  name: string;
  mimeType: string;
  bytes: number[];
}

export function attachFileToControl(
  control: HTMLElement,
  attachment: FileAttachmentPayload
): boolean {
  if (typeof File === "undefined") {
    return false;
  }
  try {
    const file = new File([new Uint8Array(attachment.bytes)], attachment.name, {
      type: attachment.mimeType || "application/pdf",
    });

    let dt: DataTransfer | null = null;
    let fileList: FileList;
    if (typeof DataTransfer !== "undefined") {
      dt = new DataTransfer();
      dt.items.add(file);
      fileList = dt.files;
    } else {
      fileList = {
        0: file,
        length: 1,
        item: (index: number) => (index === 0 ? file : null),
      } as unknown as FileList;
    }

    if (control instanceof HTMLInputElement && control.type.toLowerCase() === "file") {
      try {
        control.files = fileList;
      } catch {
        Object.defineProperty(control, "files", {
          configurable: true,
          value: fileList,
        });
      }
      control.dispatchEvent(new Event("input", { bubbles: true }));
      control.dispatchEvent(new Event("change", { bubbles: true }));
      return Boolean(control.files && control.files.length > 0);
    }

    if (dt && typeof DragEvent !== "undefined") {
      control.dispatchEvent(
        new DragEvent("drop", {
          bubbles: true,
          cancelable: true,
          dataTransfer: dt,
        })
      );
      return true;
    }
    return false;
  } catch {
    return false;
  }
}

// Fields and checks of the resource form (EM-021, taken from the former proposal modal).
export type ResourceType = "file" | "video" | "audio" | "folder" | "";

export const EMPTY_RESOURCE_FORM = {
  title: "",
  description: "",
  fileLink: "",
  videoLink: "",
  audioLink: "",
  folderDescription: "",
  folderLink: "",
};

export type ResourceFormData = typeof EMPTY_RESOURCE_FORM;

const YOUTUBE = /^(https?:\/\/)?(www\.)?(youtube\.com|youtu\.be)\/.+/;
const DRIVE = /^(https?:\/\/)?(www\.)?drive\.google\.com\/drive\/.+/;

export const resourceFormErrors = (type: ResourceType, form: ResourceFormData): Record<string, string> => {
  const errors: Record<string, string> = {};
  if (!form.title.trim()) errors.title = "Le titre est obligatoire";
  if (!form.description.trim()) errors.description = "La description est obligatoire";
  if (type === "file" && !form.fileLink.trim()) errors.fileLink = "Le lien vers le fichier est obligatoire";
  if (type === "video") {
    if (!form.videoLink.trim()) errors.videoLink = "Le lien YouTube est obligatoire";
    else if (!YOUTUBE.test(form.videoLink)) errors.videoLink = "Veuillez entrer un lien YouTube valide";
  }
  if (type === "audio" && !form.audioLink.trim()) errors.audioLink = "Le lien vers le podcast/audio est obligatoire";
  if (type === "folder") {
    if (!form.folderDescription.trim()) errors.folderDescription = "La description du dossier est obligatoire";
    if (!form.folderLink.trim()) errors.folderLink = "Le lien Google Drive est obligatoire";
    else if (!DRIVE.test(form.folderLink)) errors.folderLink = "Veuillez entrer un lien Google Drive valide";
  }
  return errors;
};

export const resourceLink = (type: ResourceType, form: ResourceFormData): string =>
  ({ file: form.fileLink, video: form.videoLink, audio: form.audioLink, folder: form.folderLink, "": "" })[type];

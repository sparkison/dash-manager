const SIZE = 256

/** A picture as a small PNG, so a photo straight from a phone will do. An SVG is sharp at any size and stays as it is. */
export async function asLogo(file: File): Promise<Blob> {
  if (file.type === "image/svg+xml") return file
  const picture = await createImageBitmap(file).catch(() => {
    throw new Error("Couldn’t read that picture. Try a PNG, JPEG, WebP or SVG.")
  })
  const scale = Math.min(1, SIZE / Math.min(picture.width, picture.height))
  // the middle square: logos are shown square
  const side = Math.min(picture.width, picture.height)
  const canvas = document.createElement("canvas")
  canvas.width = canvas.height = Math.max(1, Math.round(side * scale))
  canvas.getContext("2d")?.drawImage(picture, (picture.width - side) / 2, (picture.height - side) / 2, side, side, 0, 0, canvas.width, canvas.height)
  picture.close()
  const png = await new Promise<Blob | null>((done) => canvas.toBlob(done, "image/png"))
  if (!png) throw new Error("Couldn’t read that picture.")
  return png
}

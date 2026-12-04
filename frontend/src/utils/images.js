const MAX_EDGE = 1600
const MAX_BYTES = 5 * 1024 * 1024

export function resizeImage(file) {
  return new Promise((resolve, reject) => {
    if (!file.type.startsWith('image/')) {
      reject(new Error(`${file.name || 'This file'} is not an image.`))
      return
    }

    const image = new Image()
    const objectUrl = URL.createObjectURL(file)
    image.onload = () => {
      const scale = Math.min(1, MAX_EDGE / Math.max(image.naturalWidth, image.naturalHeight))
      const canvas = document.createElement('canvas')
      canvas.width = Math.max(1, Math.round(image.naturalWidth * scale))
      canvas.height = Math.max(1, Math.round(image.naturalHeight * scale))
      const context = canvas.getContext('2d')
      if (!context) {
        URL.revokeObjectURL(objectUrl)
        reject(new Error('This image could not be prepared. Try another photo.'))
        return
      }
      context.drawImage(image, 0, 0, canvas.width, canvas.height)
      canvas.toBlob((blob) => {
        URL.revokeObjectURL(objectUrl)
        if (!blob) {
          reject(new Error('This image could not be prepared. Try another photo.'))
          return
        }
        if (blob.size > MAX_BYTES) {
          reject(new Error(`${file.name || 'This image'} is still over 5 MB after resizing. Choose a smaller image.`))
          return
        }
        const safeName = (file.name || 'product-photo').replace(/\.[^.]+$/, '')
        resolve(new File([blob], `${safeName}.jpg`, { type: 'image/jpeg', lastModified: Date.now() }))
      }, 'image/jpeg', 0.8)
    }
    image.onerror = () => {
      URL.revokeObjectURL(objectUrl)
      reject(new Error(`${file.name || 'This image'} could not be opened. Try another photo.`))
    }
    image.src = objectUrl
  })
}
import '@tensorflow/tfjs-backend-cpu';
import {ready, setBackend} from '@tensorflow/tfjs-core';
import {load, type MobileNet} from '@tensorflow-models/mobilenet';
import {photoFoodSuggestion} from './nutrition.mjs';

const url = 'https://storage.googleapis.com/tfjs-models/savedmodel/mobilenet_v2_1.0_224/model.json';
let model: Promise<MobileNet> | undefined;

async function classifier() {
  await setBackend('cpu');
  await ready();
  return load({version:2, alpha:1.0, modelUrl:url, inputRange:[0,1]});
}

export async function suggestFoodFromPhoto(file: File) {
  const source = URL.createObjectURL(file);
  try {
    const image = new Image();
    image.src = source;
    await image.decode();
    const crop = Math.min(image.naturalWidth, image.naturalHeight);
    if (!crop || image.naturalWidth * image.naturalHeight > 24_000_000) throw new Error('Choose a photo under 24 megapixels.');
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 224;
    const context = canvas.getContext('2d');
    if (!context) throw new Error('Your browser could not open the photo.');
    context.drawImage(image, (image.naturalWidth - crop) / 2, (image.naturalHeight - crop) / 2, crop, crop, 0, 0, 224, 224);
    model ??= classifier().catch(error => {model = undefined; throw error;});
    const [result] = await (await model).classify(canvas, 1);
    return photoFoodSuggestion(result);
  } finally {URL.revokeObjectURL(source);}
}

# Food catalog and photo suggestions

Rows added to `data/food.csv` use USDA FoodData Central SR Legacy values per
100 g of the edible portion. The columns use Energy (1008), Protein (1003),
Carbohydrate by difference (1005) and Total lipid (1004). FoodData Central
record IDs: orange 169097, broccoli 170379, strawberries 167762, cucumber
168409, pineapple 169124, lemon 167746, red bell pepper 170108, cauliflower
169986, tomato 170457 and baked russet potato 170030. Recognize preparation
(plain, raw or baked) and do not apply a generic row to another recipe.

For the separate survey-based recipe rows, see [Indian dishes in Food Log](INDIAN_FOOD_CATALOG.md).

A browser-side [TensorFlow.js MobileNet model](https://github.com/tensorflow/tfjs-models/tree/master/mobilenet)
suggests a small set of supported foods from a single-item image. The first
scan fetches published model weights from Google's static TensorFlow storage;
photos are not sent there or to WellNexa. This is an ImageNet object label, not
a meal detector. Unsupported or uncertain matches prompt a manual catalog choice.
Always edit/confirm the food, quantity, meal and date. Portions and nutrient
values are never inferred from the pixels; the saved log uses the chosen
catalog record and serving size. Use barcode/label scanning for printed
nutrition and packaged-food data.

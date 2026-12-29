# Plant Disease Detection from Leaf Images

A deep-learning classifier that identifies the disease of a plant from a photo of one leaf, delivered as a web app and a REST API.
It uses **MobileNetV2 transfer learning** on the **PlantVillage** dataset and reaches **96.4 % accuracy and 95.7 % macro-F1** on 8,146 unseen test images.

- Live demo: *add your Streamlit link here*
- Presentation: [docs/presentation.pdf](docs/presentation.pdf)
- Training notebook (Google Colab): [notebooks/plant_disease_training.ipynb](notebooks/plant_disease_training.ipynb)

> The app gives a **probable** diagnosis. Always confirm it with an agricultural specialist before treating a plant.

## 1. What the project does

1. **Data:** 54,305 labelled leaf photos, 38 classes (14 crops, healthy or diseased).
2. **Model:** MobileNetV2 pretrained on ImageNet, with a new 38-class softmax head.
3. **Training:** two phases on a Colab GPU: train the new head, then fine-tune the top of the backbone.
4. **Evaluation:** accuracy, F1-score per class, confusion matrix and Grad-CAM heatmaps on a held-out test set.
5. **Application:** a Streamlit web app (French and English) and a FastAPI REST API, packaged with Docker.

## 2. Results (test set, 8,146 images never used for training)

| Metric | Value |
|---|---|
| Accuracy | **96.4 %** |
| Macro-F1 | **95.7 %** |
| Classes with F1 ≥ 0.95 | 28 of 38 |

Weakest classes: Tomato early blight (F1 0.75), Corn gray leaf spot (0.82), Tomato target spot (0.84), Tomato Septoria leaf spot (0.89).

| Training curves | Confusion matrix |
|---|---|
| ![Training curves](docs/images/training_curves.png) | ![Confusion matrix](docs/images/confusion_matrix.png) |

Training and validation curves stay close together, so the model does not show strong overfitting.

## 3. Dataset

[PlantVillage](https://www.kaggle.com/datasets/abdallahalidev/plantvillage-dataset) (colour images), downloaded in the notebook with KaggleHub. The images are **not** stored in this repository.

| Split | Images | How |
|---|---|---|
| Train | 38,013 | 70 %, stratified by class, seed 42 |
| Validation | 8,146 | 15 %, used for early stopping |
| Test | 8,146 | 15 %, used only for the final evaluation |

The classes are imbalanced, so class weights are used during training.

![Images per class](docs/images/class_distribution.png)

## 4. Model and training

| Item | Choice |
|---|---|
| Input | RGB image resized to 224 × 224, rescaled to [-1, 1] inside the model |
| Augmentation | flip, rotation, zoom, contrast, brightness (training only) |
| Backbone | MobileNetV2, ImageNet weights |
| Head | global average pooling, dropout 0.3, dense softmax with 38 outputs |
| Phase 1 | backbone frozen, 5 epochs, Adam, learning rate 1e-3 |
| Phase 2 | last 40 backbone layers unfrozen (BatchNorm kept frozen), 10 epochs, learning rate 1e-5 |
| Loss | sparse categorical cross-entropy, balanced class weights |
| Callbacks | early stopping on validation loss (patience 4), learning-rate reduction on plateau |
| Batch size | 32 |
| Tools | Google Colab GPU, TensorFlow 2.21 / Keras, scikit-learn, NumPy, Pandas, Matplotlib |

Why transfer learning: MobileNetV2 already knows general visual features (edges, textures, shapes) from ImageNet, so a small head and a light fine-tuning are enough, and the model stays small (about 2.3 million parameters).

## 5. Evaluation and interpretation

- scikit-learn computes accuracy, precision, recall and F1 per class, and the confusion matrix.
- **Grad-CAM** highlights the leaf regions that drove a prediction, to check that the model looks at lesions and not at the background.

## 6. Application

| Part | What it does |
|---|---|
| `app.py` | Streamlit app: upload or camera, top-3 diagnoses with confidence, Grad-CAM, optional field weather (Open-Meteo) |
| `api.py` | FastAPI: `POST /predict`, `POST /gradcam`, `GET /classes`, `GET /health` (interactive docs at `/docs`) |
| `core.py` | Shared model loading, preprocessing, prediction and Grad-CAM |

When the confidence is below 70 %, the app asks for a sharper photo or a specialist. Example:

```bash
curl -F "file=@samples/sample_leaf.png" http://localhost:8080/api/predict
```

## 7. Repository structure

```
app.py  backend.py  core.py  weather.py  second_opinion.py     web app and shared code
api.py                                                           REST API
model/                    trained model (plant_model.keras) and class_names.json
notebooks/                training and evaluation notebook (Google Colab)
docs/                     deployment guide, figures, presentation
Dockerfile.api  Dockerfile.web  docker-compose.yml  nginx/      containers and gateway
k8s/                      Kubernetes manifests (optional extension)
tests/                    automated tests (7)
DEPLOY.md                 how to put the app online and scale it
```

## 8. Quick start

**With Docker (recommended):**
```bash
docker compose up -d --build        # first build takes several minutes
docker compose ps                   # wait until api is "healthy"
```
Open http://localhost:8080. If that port is busy, write `PUBLIC_PORT=8081` in a file named `.env` and run `docker compose up -d` again.

**Without Docker (Python 3.12):**
```bash
python -m venv .venv && .venv\Scripts\activate      # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

**Retrain the model:** open `notebooks/plant_disease_training.ipynb` in Google Colab, choose a GPU runtime and run all cells. It downloads the dataset, trains, evaluates and saves `plant_model.keras`.

## 9. Deployment (an extension of the project)

The same code runs on Streamlit Community Cloud (single container), with Docker Compose (nginx gateway, web app and a scalable API), or on Kubernetes (replicated API pods, health probes, autoscaling). See [DEPLOY.md](DEPLOY.md) for going live and [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for the Compose and Kubernetes details.

## 10. Limitations

- **Only 14 crops.** The model always picks one of its 38 classes, even for a plant it has never seen. In the example below, a broad leaf that does not look like corn is still predicted as "Corn, Common rust" with 77 % confidence, and the 70 % threshold does not catch it. Check that the crop is supported (the app lists the crops in its sidebar).
- **Laboratory photos.** PlantVillage images are taken on uniform backgrounds, so accuracy on real field photos is expected to be lower. Test on field images (for example the PlantDoc dataset) before any real use.
- **Possible near-duplicates** of the same leaf in train and test can make the test score optimistic.
- **Sensitivity.** In one test, re-saving the same photo as a JPEG changed the top prediction, so use sharp, uncompressed photos.
- It is a decision aid, not a replacement for an agronomist.

![Out-of-scope example](docs/images/out_of_scope_example.png)

## 11. Built with

Python, TensorFlow / Keras, scikit-learn, NumPy, Pandas, Matplotlib, Streamlit, FastAPI, Docker, nginx, Open-Meteo (weather data by [Open-Meteo.com](https://open-meteo.com/)).

## 12. References

- Hughes, D. P., and Salathé, M. (2015). *An open access repository of images on plant health to enable the development of mobile disease diagnostics.* arXiv:1511.08060.
- Sandler, M., et al. (2018). *MobileNetV2: Inverted Residuals and Linear Bottlenecks.* CVPR 2018.
- Selvaraju, R. R., et al. (2017). *Grad-CAM: Visual Explanations from Deep Networks via Gradient-based Localization.* ICCV 2017.

## Author

Smati Hamdi Rabiea

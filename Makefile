.PHONY: install run demo docker deploy test clean

install:
	python -m pip install --upgrade pip
	pip install -r requirements.txt

run:
	streamlit run app.py

demo:
	ENABLE_HEAVY_NLP=false streamlit run app.py

docker:
	docker compose up -d --build

deploy:
	docker compose pull || true
	docker compose up -d --build --remove-orphans

test:
	pytest -v tests/

clean:
	rm -rf __pycache__ */__pycache__ .pytest_cache data/*.db logs/*.log

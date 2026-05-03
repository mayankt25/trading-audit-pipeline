.PHONY: run validate clean regenerate help

help:
	@echo "Trading Behaviour Analysis Pipeline"
	@echo ""
	@echo "Targets:"
	@echo "  run         - Run the full pipeline"
	@echo "  validate    - Run validation only"
	@echo "  clean       - Remove all generated artifacts"
	@echo "  regenerate  - Regenerate data and run full pipeline"
	@echo "  help        - Show this help"

run:
	python pipeline.py

validate:
	python validate.py

clean:
	rm -rf features/
	rm -rf output/
	rm -rf logs/
	rm -rf messages/
	rm -f data/trades.json
	rm -f data/economic_calendar.json

regenerate:
	python generate_data.py
	python pipeline.py

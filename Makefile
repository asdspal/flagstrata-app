.PHONY: up smoke stop

up:
	bash scripts/acceptance.sh

smoke:
	bash scripts/acceptance.sh --smoke

stop:
	bash scripts/stop.sh

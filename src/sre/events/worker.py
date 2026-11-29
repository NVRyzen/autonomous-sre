"""Event-driven incident processing.

Consumes alerts from Kafka, investigates them concurrently (bounded by the service semaphore),
and publishes the resulting reports. Offsets are committed only after the investigation
result is published, so a crash re-delivers the alert (at-least-once); the service
de-duplicates by alert id.

    python -m sre.events.worker
    python -m sre.events.worker --publish-demo   # push one simulated alert onto the topic
"""

from __future__ import annotations

import argparse
import asyncio
import json

import structlog

from sre.config import get_settings
from sre.models import Alert
from sre.service import IncidentService

log = structlog.get_logger()


async def consume(service: IncidentService | None = None) -> None:
    from aiokafka import AIOKafkaConsumer, AIOKafkaProducer

    s = get_settings()
    service = service or IncidentService()
    consumer = AIOKafkaConsumer(
        s.kafka_alerts_topic, bootstrap_servers=s.kafka_bootstrap, group_id="sre-investigators",
        enable_auto_commit=False, auto_offset_reset="earliest",
        value_deserializer=lambda b: json.loads(b.decode()),
    )
    producer = AIOKafkaProducer(
        bootstrap_servers=s.kafka_bootstrap, enable_idempotence=True,
        value_serializer=lambda v: json.dumps(v, default=str).encode(),
    )
    await consumer.start()
    await producer.start()
    async def process(msg) -> None:
        try:
            alert = Alert.model_validate(msg.value)
        except Exception:
            log.warning("worker.bad_message", offset=msg.offset)
            return
        rec = await service.handle_alert(alert)
        await producer.send_and_wait(s.kafka_results_topic, {
            "incident_id": rec.incident_id, "status": rec.status, "alert_id": alert.id,
            "report": rec.report.model_dump(mode="json") if rec.report else None,
        }, key=alert.service.encode())
        log.info("worker.investigated", incident_id=rec.incident_id, status=rec.status)

    try:
        log.info("worker.started", topic=s.kafka_alerts_topic)
        while True:
            batches = await consumer.getmany(timeout_ms=1000, max_records=16)
            msgs = [m for part in batches.values() for m in part]
            if not msgs:
                continue
            # Investigate the batch in parallel, then commit: offsets only advance past
            # alerts whose results were published.
            await asyncio.gather(*(process(m) for m in msgs))
            await consumer.commit()
    finally:
        await consumer.stop()
        await producer.stop()


async def publish_demo(scenario: str) -> None:
    from aiokafka import AIOKafkaProducer

    from sre.tools.simulated import load_scenario

    s = get_settings()
    sc = load_scenario(scenario)
    alert = Alert(**sc["alert"], scenario=scenario)
    p = AIOKafkaProducer(bootstrap_servers=s.kafka_bootstrap)
    await p.start()
    await p.send_and_wait(s.kafka_alerts_topic, alert.model_dump_json().encode())
    await p.stop()
    print(f"published {alert.id} ({scenario})")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--publish-demo", metavar="SCENARIO", nargs="?",
                    const="checkout_db_pool_exhaustion")
    args = ap.parse_args()
    asyncio.run(publish_demo(args.publish_demo) if args.publish_demo else consume())


if __name__ == "__main__":
    main()

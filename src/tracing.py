"""Optional OpenTelemetry export to Phoenix. Never export raw posting or resume."""
import os, time
def configure():
    if not os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"): return
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    provider=TracerProvider()
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
def emit(run):
    from opentelemetry import trace
    with trace.get_tracer("application-ledger").start_as_current_span("extraction",start_time=time.time_ns()-int(run["latency_ms"]*1e6)) as span:
        for key in ("model_used","escalated","escalation_reason","latency_ms","estimated_cost_usd","status"):
            if run.get(key) is not None: span.set_attribute(key,run[key])
        span.set_attribute("input_tokens",sum(x.get("input_tokens",0) for x in run["attempts"]))
        span.set_attribute("output_tokens",sum(x.get("output_tokens",0) for x in run["attempts"]))

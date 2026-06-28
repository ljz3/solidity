/*
	This file is part of solidity.

	solidity is free software: you can redistribute it and/or modify
	it under the terms of the GNU General Public License as published by
	the Free Software Foundation, either version 3 of the License, or
	(at your option) any later version.

	solidity is distributed in the hope that it will be useful,
	but WITHOUT ANY WARRANTY; without even the implied warranty of
	MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
	GNU General Public License for more details.

	You should have received a copy of the GNU General Public License
	along with solidity.  If not, see <http://www.gnu.org/licenses/>.
*/
// SPDX-License-Identifier: GPL-3.0

#include <tools/verification/VerificationTool.h>

#include <test/Common.h>

#include <libsolutil/TemporaryDirectory.h>

#include <boost/algorithm/string/predicate.hpp>
#include <boost/filesystem.hpp>
#include <boost/test/unit_test.hpp>

#include <algorithm>
#include <cstdlib>
#include <fstream>
#include <numeric>
#include <set>
#include <sstream>

using namespace solidity::tools::verification;
namespace fs = boost::filesystem;

namespace solidity::test
{

BOOST_AUTO_TEST_SUITE(VerificationTool, *boost::unit_test::label("nooptions"))

namespace
{

fs::path repoRoot()
{
	return CommonOptions::get().testPath.parent_path();
}

std::vector<Invariant> registry()
{
	return loadRegistry(repoRoot() / "verification");
}

std::string readFile(fs::path const& _path)
{
	std::ifstream input(_path.string());
	if (!input)
		throw std::runtime_error("Cannot open " + _path.string());
	std::stringstream buffer;
	buffer << input.rdbuf();
	return buffer.str();
}

}

BOOST_AUTO_TEST_CASE(registry_loader_loads_settled_invariants)
{
	auto invariants = registry();
	BOOST_REQUIRE_EQUAL(invariants.size(), 202);
	BOOST_CHECK_EQUAL(detectSolidityVersion(repoRoot() / "CMakeLists.txt"), "0.8.36");

	std::set<std::string> ids;
	for (auto const& invariant: invariants)
	{
		BOOST_CHECK(ids.insert(invariant.id).second);
		BOOST_CHECK(boost::algorithm::starts_with(invariant.id, "INV-"));
		BOOST_CHECK(!boost::algorithm::contains(invariant.sourceFile, "ambiguities.md"));
		BOOST_CHECK(!invariant.title.empty());
		BOOST_CHECK(!invariant.formalStatement.empty());
		BOOST_CHECK(!invariant.interpretation.empty());
		BOOST_CHECK(!invariant.preconditionsScope.empty());
		BOOST_CHECK(!invariant.citations.empty());
		BOOST_CHECK(invariant.sourceLine > 0);
	}
}

BOOST_AUTO_TEST_CASE(registry_loader_rejects_non_settled_or_malformed_input)
{
	BOOST_CHECK_THROW(parseMarkdownRegistry("", "verification/ambiguities.md"), std::runtime_error);
	BOOST_CHECK_THROW(
		parseMarkdownRegistry(
			"### AMB-ABI-001 - Ambiguous\n"
			"- Formal statement: x\n"
			"- Interpretation: x\n"
			"- Preconditions/scope: x\n"
			"- Citations: x\n",
			"verification/synthetic.md"
		),
		std::runtime_error
	);
	BOOST_CHECK_THROW(
		parseMarkdownRegistry(
			"### INV-UNKNOWN-001 - Unknown Prefix\n"
			"- Formal statement: x\n"
			"- Interpretation: x\n"
			"- Preconditions/scope: x\n"
			"- Citations: x\n",
			"verification/synthetic.md"
		),
		std::runtime_error
	);
	BOOST_CHECK_THROW(
		parseMarkdownRegistry(
			"### INV-ABI-001 - Missing Field\n"
			"- Formal statement: x\n"
			"- Interpretation: x\n"
			"- Preconditions/scope: x\n",
			"verification/synthetic.md"
		),
		std::runtime_error
	);
}

BOOST_AUTO_TEST_CASE(classifier_assigns_every_invariant_once)
{
	auto invariants = registry();
	auto strategies = classifyRegistry(invariants);
	BOOST_REQUIRE_EQUAL(strategies.size(), invariants.size());

	std::set<std::string> ids;
	for (auto const& strategy: strategies)
	{
		BOOST_CHECK(ids.insert(strategy.id).second);
		BOOST_CHECK(!strategy.className.empty());
		BOOST_CHECK(!strategy.symbolicBuilder.empty());
		BOOST_CHECK(strategy.symbolicTimeoutSeconds > 0);
		BOOST_CHECK(!strategy.fuzzFallback.empty());
	}
}

BOOST_AUTO_TEST_CASE(symbolic_attempt_is_recorded_before_fuzz_fallback)
{
	auto invariants = registry();
	auto strategies = classifyRegistry(invariants);
	util::TemporaryDirectory tempDir("verification-tool-test");
	VerificationRun run(invariants, strategies, "0.8.36", tempDir.path());

	std::string id = invariants.front().id;
	auto job = run.launchFuzzJob({id});
	BOOST_REQUIRE_EQUAL(job.type, "fuzz");
	BOOST_REQUIRE_EQUAL(job.createdSymbolicAttempts.size(), 1);
	BOOST_CHECK_EQUAL(job.createdSymbolicAttempts.front(), id);
	BOOST_CHECK(run.status(id) == InvariantStatus::BlockedByTooling);
	BOOST_CHECK(fs::exists(run.artifactDirectory() / "queries" / (id + ".smt2")));
	BOOST_CHECK(fs::exists(run.artifactDirectory() / "logs" / (id + ".symbolic.json")));
	BOOST_CHECK(fs::exists(run.artifactDirectory() / "logs" / (id + ".fuzz.json")));
	BOOST_CHECK(fs::exists(run.artifactDirectory() / "coverage" / (id + ".json")));
	std::string const query = readFile(run.artifactDirectory() / "queries" / (id + ".smt2"));
	BOOST_CHECK(boost::algorithm::contains(query, "(assert"));
	BOOST_CHECK(!boost::algorithm::contains(query, "(assert (not (= wordSizeBytes 32)))"));
	BOOST_CHECK(!boost::algorithm::contains(query, "concrete obligation encoding is supplied"));
	std::string const symbolicLog = readFile(run.artifactDirectory() / "logs" / (id + ".symbolic.json"));
	BOOST_CHECK(boost::algorithm::contains(symbolicLog, "symbolic_inconclusive"));
	BOOST_CHECK(boost::algorithm::contains(symbolicLog, "proof_certificate"));
	BOOST_CHECK(boost::algorithm::contains(symbolicLog, "none"));
}

BOOST_AUTO_TEST_CASE(job_status_transitions_are_deterministic)
{
	BOOST_CHECK(transitionJobState(JobState::Queued, JobEvent::Start) == JobState::Running);
	BOOST_CHECK(transitionJobState(JobState::Running, JobEvent::Complete) == JobState::Completed);
	BOOST_CHECK(transitionJobState(JobState::Queued, JobEvent::Timeout) == JobState::TimedOut);
	BOOST_CHECK(transitionJobState(JobState::Running, JobEvent::Fail) == JobState::Failed);
	BOOST_CHECK(transitionJobState(JobState::Running, JobEvent::Cancel) == JobState::Cancelled);
	BOOST_CHECK(transitionJobState(JobState::Completed, JobEvent::Fail) == JobState::Completed);
}

BOOST_AUTO_TEST_CASE(progress_reports_and_mcp_schemas_are_generic)
{
	auto invariants = registry();
	auto strategies = classifyRegistry(invariants);
	util::TemporaryDirectory tempDir("verification-tool-test");
	VerificationRun run(invariants, strategies, "0.8.36", tempDir.path());
	Json report = run.progressReportJson();
	BOOST_CHECK_EQUAL(report["total_invariants"].get<size_t>(), 202);
	BOOST_CHECK_EQUAL(report["counts_by_status"]["registered"].get<size_t>(), 202);
	BOOST_CHECK(report["counts_by_source_file"].size() >= 9);
	BOOST_CHECK(report["counts_by_class"].size() > 10);
	BOOST_CHECK(report["counts_by_symbolic_strategy"].size() >= 4);

	Json schemas = mcpToolSchemas();
	BOOST_CHECK_EQUAL(schemas.size(), 10);
	std::set<std::string> names;
	for (auto const& tool: schemas)
		names.insert(tool["name"].get<std::string>());
	BOOST_CHECK(names.count("list_invariants"));
	BOOST_CHECK(names.count("launch_symbolic_job"));
	BOOST_CHECK(names.count("launch_fuzz_job"));
	BOOST_CHECK(names.count("run_invariant_tests"));
	BOOST_CHECK(names.count("progress_report"));
}

BOOST_AUTO_TEST_CASE(cache_key_changes_for_each_relevant_input)
{
	CacheKeyInput base{"source", "settings", "compiler", "cancun", "metadata", "model-checker", "abi"};
	std::string const baseKey = cacheKey(base);

	auto changed = base;
	changed.sourceContents = "source2";
	BOOST_CHECK_NE(baseKey, cacheKey(changed));
	changed = base;
	changed.compilerSettings = "settings2";
	BOOST_CHECK_NE(baseKey, cacheKey(changed));
	changed = base;
	changed.compilerBinaryHash = "compiler2";
	BOOST_CHECK_NE(baseKey, cacheKey(changed));
	changed = base;
	changed.evmVersion = "prague";
	BOOST_CHECK_NE(baseKey, cacheKey(changed));
	changed = base;
	changed.metadataSettings = "metadata2";
	BOOST_CHECK_NE(baseKey, cacheKey(changed));
	changed = base;
	changed.modelCheckerSettings = "model-checker2";
	BOOST_CHECK_NE(baseKey, cacheKey(changed));
}

BOOST_AUTO_TEST_CASE(executable_test_registry_covers_every_invariant)
{
	auto invariants = registry();
	auto strategies = classifyRegistry(invariants);
	InvariantTestRegistry testRegistry(invariants, strategies);
	BOOST_REQUIRE_EQUAL(testRegistry.registrations().size(), 202);

	std::set<std::string> ids;
	for (auto const& registration: testRegistry.registrations())
	{
		BOOST_CHECK(ids.insert(registration.id).second);
		BOOST_CHECK(!registration.generatorFamily.empty());
		BOOST_CHECK(!registration.oracleFamily.empty());
		BOOST_CHECK(!registration.checker.empty());
		BOOST_CHECK(!registration.strategyClass.empty());
		BOOST_CHECK(!boost::algorithm::icontains(registration.generatorFamily, "placeholder"));
		BOOST_CHECK(!boost::algorithm::icontains(registration.oracleFamily, "placeholder"));
		BOOST_CHECK(!boost::algorithm::icontains(registration.oracleFamily, "unsupported"));
		BOOST_CHECK(!boost::algorithm::icontains(registration.checker, "placeholder"));
		BOOST_CHECK(!boost::algorithm::icontains(registration.checker, "pass-through"));
	}
}

BOOST_AUTO_TEST_CASE(known_true_positive_exclusion_keeps_registry_complete)
{
	auto invariants = registry();
	auto strategies = classifyRegistry(invariants);
	InvariantTestRegistry testRegistry(invariants, strategies);

	BOOST_REQUIRE_EQUAL(invariants.size(), 202);
	BOOST_REQUIRE_EQUAL(testRegistry.registrations().size(), 202);
	BOOST_REQUIRE(knownTruePositiveInvariantIds().count("INV-TYPE-009"));
	BOOST_CHECK(std::any_of(invariants.begin(), invariants.end(), [](Invariant const& _invariant) {
		return _invariant.id == "INV-TYPE-009";
	}));

	auto broadSelection = testRegistry.select();
	BOOST_CHECK_EQUAL(broadSelection.size(), 201);
	BOOST_CHECK(std::none_of(broadSelection.begin(), broadSelection.end(), [](InvariantTestRegistration const& _registration) {
		return _registration.id == "INV-TYPE-009";
	}));

	BOOST_CHECK_THROW(testRegistry.select({"INV-TYPE-009"}), std::runtime_error);

	auto mixedSelection = testRegistry.select({"INV-TYPE-009", "INV-ABI-001"});
	BOOST_REQUIRE_EQUAL(mixedSelection.size(), 1);
	BOOST_CHECK_EQUAL(mixedSelection.front().id, "INV-ABI-001");

	auto overrideSelection = testRegistry.select({"INV-TYPE-009"}, {}, true);
	BOOST_REQUIRE_EQUAL(overrideSelection.size(), 1);
	BOOST_CHECK_EQUAL(overrideSelection.front().id, "INV-TYPE-009");
}

BOOST_AUTO_TEST_CASE(seeded_generation_is_reproducible)
{
	auto invariants = registry();
	auto strategies = classifyRegistry(invariants);
	util::TemporaryDirectory tempDir("verification-tool-test");
	VerificationRun run(invariants, strategies, "0.8.36", tempDir.path());
	InvariantTestRunner runner(run);
	InvariantTestRegistry testRegistry(invariants, strategies);

	auto const& registration = testRegistry.registrationById("INV-ABI-001");
	auto const settings = testRegistry.settingsMatrix(registration).front();
	auto first = runner.generateCase(registration, settings, 0, 12345);
	auto second = runner.generateCase(registration, settings, 0, 12345);
	BOOST_CHECK_EQUAL(util::jsonCompactPrint(toJson(first)), util::jsonCompactPrint(toJson(second)));
	BOOST_CHECK(runner.evaluate(first, registration).passed);
}

BOOST_AUTO_TEST_CASE(global_009_contract_code_dependency_oracle_matches_compiler)
{
	auto invariants = registry();
	auto strategies = classifyRegistry(invariants);
	util::TemporaryDirectory tempDir("verification-tool-test");
	VerificationRun run(invariants, strategies, "0.8.36", tempDir.path());
	InvariantTestRunner runner(run);
	InvariantTestRegistry testRegistry(invariants, strategies);

	auto const& registration = testRegistry.registrationById("INV-GLOBAL-009");
	BOOST_CHECK_EQUAL(registration.oracleFamily, "contract_type_code_oracle");
	auto const settings = testRegistry.settingsMatrix(registration).front();
	auto generated = runner.generateCase(registration, settings, 0, 7001);
	BOOST_REQUIRE(generated.input.contains("bytecode_dependency_cases"));
	BOOST_CHECK_EQUAL(generated.expectedModel["allowed_derived_base_creation"].get<bool>(), true);
	BOOST_CHECK_EQUAL(generated.expectedModel["allowed_derived_base_runtime"].get<bool>(), true);
	BOOST_CHECK_EQUAL(generated.expectedModel["rejected_direct_self_creation"].get<bool>(), true);
	BOOST_CHECK_EQUAL(generated.expectedModel["rejected_reachable_inherited_cycle"].get<bool>(), true);
	BOOST_CHECK_EQUAL(generated.expectedModel["circular_error_code"].get<std::string>(), "7813");

	auto result = runner.evaluate(generated, registration);
	BOOST_REQUIRE(result.backendObserved);
	BOOST_CHECK(result.passed);
	BOOST_CHECK(result.outcome == ObligationOutcome::Proved);
	BOOST_CHECK_EQUAL(result.actual["allowed_derived_base_creation"].get<bool>(), true);
	BOOST_CHECK_EQUAL(result.actual["allowed_derived_base_runtime"].get<bool>(), true);
	BOOST_CHECK_EQUAL(result.actual["rejected_direct_self_creation"].get<bool>(), true);
	BOOST_CHECK_EQUAL(result.actual["rejected_reachable_inherited_cycle"].get<bool>(), true);
	BOOST_CHECK_EQUAL(result.actual["circular_error_code"].get<std::string>(), "7813");
	BOOST_CHECK_EQUAL(result.evidence["allowed_derived_base_creation"]["diagnostic_errors"].get<size_t>(), 0);
	BOOST_CHECK_EQUAL(result.evidence["allowed_derived_base_runtime"]["diagnostic_errors"].get<size_t>(), 0);
	BOOST_CHECK_EQUAL(result.evidence["rejected_direct_self_creation"]["has_error_7813"].get<bool>(), true);
	BOOST_CHECK_EQUAL(result.evidence["rejected_reachable_inherited_cycle"]["has_error_7813"].get<bool>(), true);
}

BOOST_AUTO_TEST_CASE(evaluate_fails_when_expected_model_differs_from_backend_observation)
{
	auto invariants = registry();
	auto strategies = classifyRegistry(invariants);
	util::TemporaryDirectory tempDir("verification-tool-test");
	VerificationRun run(invariants, strategies, "0.8.36", tempDir.path());
	InvariantTestRunner runner(run);
	InvariantTestRegistry testRegistry(invariants, strategies);

	auto const& registration = testRegistry.registrationById("INV-ABI-001");
	auto const settings = testRegistry.settingsMatrix(registration).front();
	auto generated = runner.generateCase(registration, settings, 0, 12345);
	generated.expectedModel["function_count"] = 999;

	auto result = runner.evaluate(generated, registration);
	BOOST_CHECK(!result.passed);
	BOOST_CHECK(result.outcome == ObligationOutcome::Counterexample);
	BOOST_CHECK(result.backendObserved);
	BOOST_CHECK_NE(result.actual["function_count"].get<size_t>(), generated.expectedModel["function_count"].get<size_t>());
}

BOOST_AUTO_TEST_CASE(settings_matrix_is_deterministic_and_filters_illegal_combinations)
{
	auto invariants = registry();
	auto strategies = classifyRegistry(invariants);
	InvariantTestRegistry testRegistry(invariants, strategies);
	auto const& registration = testRegistry.registrationById("INV-ABI-001");
	auto first = testRegistry.settingsMatrix(registration);
	auto second = testRegistry.settingsMatrix(registration);
	BOOST_REQUIRE(!first.empty());

	Json firstJson = Json::array();
	Json secondJson = Json::array();
	for (auto const& settings: first)
	{
		BOOST_CHECK(!(settings.viaIR && settings.abiCoder == "v1"));
		firstJson.push_back(toJson(settings));
	}
	for (auto const& settings: second)
		secondJson.push_back(toJson(settings));
	BOOST_CHECK_EQUAL(util::jsonCompactPrint(firstJson), util::jsonCompactPrint(secondJson));
	BOOST_CHECK(std::any_of(first.begin(), first.end(), [](TestSettings const& _settings) { return !_settings.optimizerEnabled; }));
	BOOST_CHECK(std::any_of(first.begin(), first.end(), [](TestSettings const& _settings) { return _settings.optimizerEnabled; }));
}

BOOST_AUTO_TEST_CASE(priority_first_scheduler_orders_selected_invariants)
{
	auto invariants = registry();
	auto strategies = classifyRegistry(invariants);
	util::TemporaryDirectory tempDir("verification-tool-test");
	VerificationRun run(invariants, strategies, "0.8.36", tempDir.path());
	InvariantTestRunner runner(run);
	InvariantTestOptions options;
	options.ids = {"INV-GLOBAL-001", "INV-ABI-001", "INV-TYPE-034"};

	auto schedule = runner.schedule(options);
	BOOST_REQUIRE_EQUAL(schedule.size(), 3);
	BOOST_CHECK_EQUAL(schedule.front().id, "INV-ABI-001");
	BOOST_CHECK(schedule.front().priority >= schedule.back().priority);
}

BOOST_AUTO_TEST_CASE(smoke_runner_writes_reports_and_logs)
{
	auto invariants = registry();
	auto strategies = classifyRegistry(invariants);
	util::TemporaryDirectory tempDir("verification-tool-test");
	VerificationRun run(invariants, strategies, "0.8.36", tempDir.path());
	InvariantTestOptions options;
	options.ids = {"INV-ABI-001"};
	options.smoke = true;
	options.seed = 7;

	auto report = run.runInvariantTests(options);
	BOOST_CHECK_EQUAL(report.failedCases, 0);
	BOOST_CHECK(report.totalCases > 0);
	BOOST_CHECK_EQUAL(report.totalCases, report.passedCases);
	BOOST_CHECK(run.status("INV-ABI-001") == InvariantStatus::FuzzNoFindings);
	BOOST_CHECK(fs::exists(run.artifactDirectory() / "reports" / "progress.json"));
	BOOST_CHECK(fs::exists(run.artifactDirectory() / "reports" / "progress.md"));
	BOOST_CHECK(fs::exists(run.artifactDirectory() / "logs" / "INV-ABI-001.test.jsonl"));
	std::string const log = readFile(run.artifactDirectory() / "logs" / "INV-ABI-001.test.jsonl");
	BOOST_CHECK(boost::algorithm::contains(log, "\"backend_observed\":true"));
	BOOST_CHECK(boost::algorithm::contains(log, "\"actual\""));
}

BOOST_AUTO_TEST_CASE(runtime_selection_requires_configured_vm)
{
	if (std::getenv("ETH_EVMONE") != nullptr)
		return;

	auto invariants = registry();
	auto strategies = classifyRegistry(invariants);
	util::TemporaryDirectory tempDir("verification-tool-test");
	VerificationRun run(invariants, strategies, "0.8.36", tempDir.path());
	InvariantTestOptions options;
	options.ids = {"INV-CALL-001"};
	options.smoke = true;
	BOOST_CHECK_THROW(run.runInvariantTests(options), std::runtime_error);
}

BOOST_AUTO_TEST_CASE(runtime_selection_rejects_fake_vm_path)
{
	auto invariants = registry();
	auto strategies = classifyRegistry(invariants);
	util::TemporaryDirectory tempDir("verification-tool-test");
	VerificationRun run(invariants, strategies, "0.8.36", tempDir.path());
	InvariantTestOptions options;
	options.ids = {"INV-CALL-001"};
	options.smoke = true;
	options.vmPath = "/definitely/not/a/vm";
	BOOST_CHECK_THROW(run.runInvariantTests(options), std::runtime_error);
	BOOST_CHECK(run.status("INV-CALL-001") == InvariantStatus::Registered);
}

BOOST_AUTO_TEST_SUITE_END()

} // namespace solidity::test

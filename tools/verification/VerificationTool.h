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

#pragma once

#include <libsolutil/JSON.h>

#include <boost/filesystem/path.hpp>

#include <map>
#include <optional>
#include <set>
#include <string>
#include <vector>
#include <functional>

namespace solidity::tools::verification
{

enum class InvariantStatus
{
	Registered,
	SymbolicQueued,
	SymbolicProved,
	SymbolicCounterexample,
	SymbolicInconclusive,
	FuzzQueued,
	FuzzCounterexample,
	FuzzNoFindings,
	BlockedByTooling
};

enum class JobState
{
	Queued,
	Running,
	Completed,
	TimedOut,
	Failed,
	Cancelled
};

enum class JobEvent
{
	Start,
	Complete,
	Timeout,
	Fail,
	Cancel
};

enum class ObligationOutcome
{
	Proved,
	Counterexample,
	Inconclusive,
	BlockedByTooling
};

struct Invariant
{
	std::string id;
	std::string title;
	std::string sourceFile;
	size_t sourceLine = 0;
	std::string formalStatement;
	std::string interpretation;
	std::string preconditionsScope;
	std::string citations;
};

struct Strategy
{
	std::string id;
	std::string className;
	std::string symbolicBuilder;
	std::string symbolicStrategy;
	uint32_t symbolicTimeoutSeconds = 0;
	std::string fuzzFallback;
	uint32_t defaultPriority = 0;
};

struct CacheKeyInput
{
	std::string sourceContents;
	std::string compilerSettings;
	std::string compilerBinaryHash;
	std::string evmVersion;
	std::string metadataSettings;
	std::string modelCheckerSettings;
	std::string targetOutputs;
};

struct Job
{
	std::string jobId;
	std::string runId;
	std::string type;
	JobState state = JobState::Queued;
	std::vector<std::string> ids;
	std::vector<std::string> createdSymbolicAttempts;
	boost::filesystem::path artifactDirectory;
	std::string logExcerpt;
};

struct TestSettings
{
	bool optimizerEnabled = false;
	uint32_t optimizerRuns = 0;
	bool viaIR = false;
	std::string metadataHash = "ipfs";
	bool appendCBOR = true;
	bool useLiteralContent = false;
	std::string abiCoder = "v2";
	std::string evmVersion = "current-default";
};

struct GeneratedCase
{
	std::string invariantId;
	std::string caseId;
	std::string generatorFamily;
	std::string oracleFamily;
	TestSettings settings;
	uint64_t seed = 0;
	uint64_t iteration = 0;
	bool requiresRuntimeVM = false;
	Json input;
	Json expectedModel;
};

struct ObservedResult
{
	ObligationOutcome outcome = ObligationOutcome::Inconclusive;
	std::string checker;
	std::string backend;
	std::string reason;
	bool backendObserved = false;
	Json actual = Json::object();
	Json evidence = Json::object();
};

struct OracleResult
{
	bool passed = false;
	std::string oracleFamily;
	ObligationOutcome outcome = ObligationOutcome::Inconclusive;
	std::string summary;
	std::string reason;
	bool backendObserved = false;
	Json expected;
	Json actual;
	Json evidence;
};

struct Counterexample
{
	GeneratedCase generatedCase;
	OracleResult oracleResult;
	std::string reproduceCommand;
	boost::filesystem::path artifactDirectory;
};

struct InvariantTestRegistration
{
	std::string id;
	std::string generatorFamily;
	std::string oracleFamily;
	std::string checker;
	std::string strategyClass;
	uint32_t priority = 0;
	bool requiresRuntimeVM = false;
};

struct InvariantTestOptions
{
	std::set<std::string> ids;
	std::set<std::string> classes;
	uint64_t seed = 0;
	std::optional<uint64_t> iterations;
	std::optional<uint32_t> seconds;
	bool smoke = false;
	std::optional<std::string> vmPath;
	bool includeKnownTruePositives = false;
	bool continuous = false;
	std::function<bool()> stopRequested;
};

struct InvariantTestReport
{
	std::string runId;
	std::string registryHash;
	std::string solidityVersion;
	boost::filesystem::path artifactDirectory;
	std::vector<std::string> selectedIds;
	uint64_t totalCases = 0;
	uint64_t passedCases = 0;
	uint64_t failedCases = 0;
	uint64_t inconclusiveCases = 0;
	uint64_t blockedCases = 0;
	bool interrupted = false;
	Json casesByInvariant = Json::object();
	Json casesByClass = Json::object();
	Json statusesByInvariant = Json::object();
	std::vector<Counterexample> counterexamples;
};

std::string toString(InvariantStatus _status);
std::string toString(JobState _state);
std::string toString(ObligationOutcome _outcome);
InvariantStatus invariantStatusFromString(std::string const& _status);
JobState transitionJobState(JobState _state, JobEvent _event);

Json toJson(Invariant const& _invariant);
Json toJson(Strategy const& _strategy);
Json toJson(Job const& _job);
Json toJson(TestSettings const& _settings);
Json toJson(GeneratedCase const& _case);
Json toJson(ObservedResult const& _result);
Json toJson(OracleResult const& _result);
Json toJson(Counterexample const& _counterexample);
Json toJson(InvariantTestRegistration const& _registration);
Json toJson(InvariantTestReport const& _report);

std::string detectSolidityVersion(boost::filesystem::path const& _cmakeLists);
std::vector<Invariant> parseMarkdownRegistry(std::string const& _contents, std::string const& _sourceFile);
std::vector<Invariant> loadRegistry(boost::filesystem::path const& _verificationDirectory);
std::string registryHash(std::vector<Invariant> const& _registry);
std::set<std::string> const& knownTruePositiveInvariantIds();

Strategy classifyInvariant(Invariant const& _invariant);
std::vector<Strategy> classifyRegistry(std::vector<Invariant> const& _registry);
Strategy const& strategyById(std::vector<Strategy> const& _strategies, std::string const& _id);

std::string cacheKey(CacheKeyInput const& _input);
Json mcpToolSchemas();

class InvariantTestRegistry
{
public:
	InvariantTestRegistry(std::vector<Invariant> const& _registry, std::vector<Strategy> const& _strategies);

	std::vector<InvariantTestRegistration> const& registrations() const { return m_registrations; }
	InvariantTestRegistration const& registrationById(std::string const& _id) const;
	std::vector<InvariantTestRegistration> select(
		std::set<std::string> const& _ids = {},
		std::set<std::string> const& _classes = {},
		bool _includeKnownTruePositives = false
	) const;
	std::vector<TestSettings> settingsMatrix(InvariantTestRegistration const& _registration) const;

private:
	std::vector<InvariantTestRegistration> m_registrations;
};

class VerificationRun
{
public:
	VerificationRun(
		std::vector<Invariant> _registry,
		std::vector<Strategy> _strategies,
		std::string _solidityVersion,
		boost::filesystem::path _artifactRoot
	);

	std::string const& runId() const { return m_runId; }
	std::string const& registryHashValue() const { return m_registryHash; }
	std::string const& solidityVersion() const { return m_solidityVersion; }
	boost::filesystem::path const& artifactDirectory() const { return m_runDirectory; }

	std::vector<Invariant> const& registry() const { return m_registry; }
	std::vector<Strategy> const& strategies() const { return m_strategies; }

	Invariant const& invariantById(std::string const& _id) const;
	InvariantStatus status(std::string const& _id) const;
	std::vector<Invariant> listInvariants(
		std::set<std::string> const& _ids = {},
		std::set<std::string> const& _prefixes = {},
		std::set<std::string> const& _sourceFiles = {},
		std::set<std::string> const& _classes = {},
		std::set<InvariantStatus> const& _statuses = {},
		std::string const& _text = {}
	) const;

	Job launchSymbolicJob(std::vector<std::string> const& _ids, uint32_t _timeoutSeconds = 0, uint32_t _priority = 0);
	Job launchFuzzJob(std::vector<std::string> const& _ids, uint32_t _seconds = 0, uint32_t _maxInputs = 0, uint32_t _priority = 0, std::string const& _corpus = {});

	Json progressReportJson() const;
	std::string progressReportMarkdown() const;
	Json artifactListing(std::string const& _kind = "all") const;
	InvariantTestReport runInvariantTests(InvariantTestOptions const& _options);

	friend class InvariantTestRunner;

private:
	void writeRegistrySnapshot() const;
	void writeText(boost::filesystem::path const& _path, std::string const& _contents) const;
	void writeJson(boost::filesystem::path const& _path, Json const& _json) const;
	Job makeJob(std::string _type, std::vector<std::string> _ids);
	void recordSymbolicAttempt(std::string const& _id, Strategy const& _strategy, Job& _job, uint32_t _timeoutSeconds, uint32_t _priority);
	void recordFuzzAttempt(std::string const& _id, Strategy const& _strategy, Job& _job, uint32_t _seconds, uint32_t _maxInputs, uint32_t _priority, std::string const& _corpus);
	void ensureKnownIds(std::vector<std::string> const& _ids) const;

	std::vector<Invariant> m_registry;
	std::vector<Strategy> m_strategies;
	std::map<std::string, InvariantStatus> m_statuses;
	std::set<std::string> m_symbolicAttempts;
	std::string m_solidityVersion;
	std::string m_registryHash;
	std::string m_runId;
	boost::filesystem::path m_runDirectory;
	uint64_t m_nextJob = 1;
};

class InvariantTestRunner
{
public:
	explicit InvariantTestRunner(VerificationRun& _run);

	InvariantTestReport run(InvariantTestOptions const& _options);
	std::vector<InvariantTestRegistration> schedule(InvariantTestOptions const& _options) const;
	GeneratedCase generateCase(InvariantTestRegistration const& _registration, TestSettings const& _settings, uint64_t _iteration, uint64_t _userSeed) const;
	OracleResult evaluate(GeneratedCase const& _case, InvariantTestRegistration const& _registration, InvariantTestOptions const& _options = {}) const;

private:
	void requireRuntimeVM(std::vector<InvariantTestRegistration> const& _selected, InvariantTestOptions const& _options) const;
	bool shouldStop(InvariantTestOptions const& _options) const;
	void recordCase(InvariantTestReport& _report, InvariantTestRegistration const& _registration, GeneratedCase const& _case, OracleResult const& _result) const;
	Counterexample writeCounterexample(InvariantTestRegistration const& _registration, GeneratedCase const& _case, OracleResult const& _result) const;
	void writeReports(InvariantTestReport const& _report) const;

	VerificationRun& m_run;
	InvariantTestRegistry m_registry;
};

} // namespace solidity::tools::verification

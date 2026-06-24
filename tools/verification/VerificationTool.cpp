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

#include <libsolutil/JSON.h>
#include <libsolutil/picosha2.h>

#include <boost/algorithm/string.hpp>
#include <boost/filesystem.hpp>
#include <boost/range/iterator_range.hpp>

#include <algorithm>
#include <chrono>
#include <fstream>
#include <iomanip>
#include <optional>
#include <regex>
#include <sstream>
#include <stdexcept>

using namespace std::string_literals;
namespace fs = boost::filesystem;

namespace solidity::tools::verification
{

namespace
{

static std::set<std::string> const c_allowedPrefixes{
	"ABI",
	"CALL",
	"COMP",
	"CONTRACT",
	"GLOBAL",
	"LAYOUT",
	"SRC",
	"TYPE",
	"YUL"
};

static std::vector<std::string> const c_requiredFields{
	"Formal statement",
	"Interpretation",
	"Preconditions/scope",
	"Citations"
};

struct PendingInvariant
{
	Invariant invariant;
	std::map<std::string, std::string> fields;
	std::optional<std::string> currentField;
};

struct Rule
{
	std::string prefix;
	std::vector<std::pair<int, int>> ranges;
	std::string className;
	std::string symbolicBuilder;
	std::string symbolicStrategy;
	uint32_t symbolicTimeoutSeconds;
	std::string fuzzFallback;
	uint32_t defaultPriority;
};

std::vector<Rule> const& rules()
{
	static std::vector<Rule> const ruleSet{
		{"INV-ABI", {{1, 3}, {5, 12}, {20, 20}, {22, 22}}, "ABI encoding algebra", "AlgebraicSMTObligation", "SMT byte-vector/integer obligations over selectors, lengths, offsets, padding, and helper equivalences", 30, "invariant_abi_fuzzer", 80},
		{"INV-ABI", {{4, 4}, {13, 13}}, "ABI type projection", "FrontendStaticObligation", "Frontend ABI canonical type projection and dynamic/static classification", 10, "invariant_sol_frontend_fuzzer", 70},
		{"INV-ABI", {{14, 16}, {23, 23}}, "Event/error wire format", "CompilerOutputObligation", "Compiler-output and SMT obligations over topics, selectors, indexed hashing, and custom error payloads", 10, "invariant_abi_fuzzer", 75},
		{"INV-ABI", {{17, 19}}, "ABI JSON schema", "CompilerOutputObligation", "Compiler ABI JSON field, tuple component, and special-function schema checks", 10, "invariant_sol_frontend_fuzzer", 60},
		{"INV-ABI", {{21, 21}}, "Packed encoding", "AlgebraicSMTObligation", "Bounded SMT obligations for in-place and array element packing", 30, "invariant_abi_fuzzer", 70},

		{"INV-COMP", {{1, 7}}, "Metadata and CBOR", "CompilerOutputObligation", "Compiler metadata JSON, canonical formatting, bytecode suffix, and CBOR trailer checks", 10, "invariant_metadata_layout_fuzzer", 70},
		{"INV-COMP", {{8, 8}, {10, 11}, {13, 13}}, "Yul optimizer structural contracts", "YulOptimizerObligation", "Yul AST pass obligations for uniqueness, normal form, removal scope, and retained side effects", 10, "invariant_yul_fuzzer", 65},
		{"INV-COMP", {{9, 9}, {12, 12}}, "Yul optimizer semantic/store contracts", "YulOptimizerObligation", "Yul optimizer SMT-equivalence or store-state obligation after documented prerequisites", 60, "invariant_yul_fuzzer", 85},

		{"INV-CONTRACT", {{1, 4}}, "Visibility and getters", "FrontendStaticObligation", "Frontend symbol visibility, generated getter signatures, and internal/external lookup checks", 10, "invariant_sol_frontend_fuzzer", 60},
		{"INV-CONTRACT", {{5, 6}}, "Mutability restrictions", "FrontendStaticObligation", "Frontend mutability restrictions plus IR/staticcall obligation metadata", 10, "invariant_sol_runtime_fuzzer", 70},
		{"INV-CONTRACT", {{7, 8}}, "Receive/fallback shape and dispatch", "FrontendStaticObligation", "Special-function declaration shape and dispatch obligation metadata", 10, "invariant_sol_runtime_fuzzer", 70},
		{"INV-CONTRACT", {{9, 10}}, "Overload rules", "FrontendStaticObligation", "ABI collision and unique overload resolution checks", 10, "invariant_sol_frontend_fuzzer", 60},
		{"INV-CONTRACT", {{11, 12}}, "Custom errors", "FrontendStaticObligation", "Custom error declaration, inheritance, construction, and external catch boundary checks", 10, "invariant_sol_runtime_fuzzer", 65},
		{"INV-CONTRACT", {{13, 15}}, "Constants and immutables", "CompilerOutputObligation", "Storage exclusion, immutable patching, and constant-expression compiler-output checks", 10, "invariant_metadata_layout_fuzzer", 65},
		{"INV-CONTRACT", {{16, 17}}, "Interfaces", "FrontendStaticObligation", "Interface restrictions and virtuality checks", 10, "invariant_sol_frontend_fuzzer", 55},
		{"INV-CONTRACT", {{18, 21}, {43, 43}}, "Libraries", "CompilerOutputObligation", "Library call, selector convention, restriction, and copy-boundary compiler/runtime checks", 10, "invariant_sol_runtime_fuzzer", 75},
		{"INV-CONTRACT", {{22, 28}, {31, 33}}, "Inheritance and overriding", "FrontendStaticObligation", "C3 linearization, override eligibility, specifier, shadowing, and dynamic dispatch checks", 10, "invariant_sol_frontend_fuzzer", 65},
		{"INV-CONTRACT", {{29, 30}, {34, 35}}, "Constructors and abstract contracts", "FrontendStaticObligation", "Constructor graph, runtime-code exclusion, argument completeness, uniqueness, and abstract-instantiation checks", 10, "invariant_sol_runtime_fuzzer", 65},
		{"INV-CONTRACT", {{36, 39}}, "Modifiers", "FrontendStaticObligation", "Modifier inheritance, placeholder insertion, evaluation order, and return-flow obligation metadata", 10, "invariant_sol_runtime_fuzzer", 70},
		{"INV-CONTRACT", {{40, 42}}, "using for", "FrontendStaticObligation", "Attachment, function-list/operator, lexical-scope, and global-extension checks", 10, "invariant_sol_frontend_fuzzer", 55},

		{"INV-CALL", {{1, 3}}, "Internal/external calls", "ExecutionSMTObligation", "Execution obligation metadata for jump vs message call behavior and memory copying", 60, "invariant_sol_runtime_fuzzer", 80},
		{"INV-CALL", {{4, 5}}, "Named calls and creation availability", "FrontendStaticObligation", "Named parameter matching and known creation target checks", 10, "invariant_sol_frontend_fuzzer", 55},
		{"INV-CALL", {{6, 7}}, "Contract creation semantics", "ExecutionSMTObligation", "Execution SMT obligation metadata for creation failure, value, salt, and constructor inputs", 60, "invariant_sol_runtime_fuzzer", 75},
		{"INV-CALL", {{8, 8}, {10, 11}, {15, 15}, {17, 18}}, "Evaluation, scoping, unchecked, require, try target", "ExecutionSMTObligation", "Frontend plus execution obligation metadata for order, lexical unchecked scope, eager require, and try targets", 60, "invariant_sol_runtime_fuzzer", 70},
		{"INV-CALL", {{9, 9}}, "Default values", "AlgebraicSMTObligation", "SMT obligation over default(T) and compiler initialization checks", 30, "invariant_sol_runtime_fuzzer", 60},
		{"INV-CALL", {{12, 14}, {16, 16}, {19, 20}}, "Exceptions and error dispatch", "ExecutionSMTObligation", "Execution obligation metadata for revert atomicity, bubbling, panic codes, catch dispatch, and state effects", 60, "invariant_sol_runtime_fuzzer", 80},

		{"INV-GLOBAL", {{1, 2}}, "Unit suffixes", "AlgebraicSMTObligation", "Algebraic literal multiplier obligations", 30, "invariant_sol_frontend_fuzzer", 50},
		{"INV-GLOBAL", {{5, 5}}, "addmod and mulmod", "AlgebraicSMTObligation", "Integer obligation over arbitrary-precision intermediate arithmetic and non-zero modulus", 30, "invariant_sol_runtime_fuzzer", 65},
		{"INV-GLOBAL", {{6, 7}}, "Hash and signature built-ins", "FrontendStaticObligation", "Static type and structural crypto builtin obligations", 10, "invariant_sol_runtime_fuzzer", 60},
		{"INV-GLOBAL", {{8, 8}}, "erc7201 formula", "AlgebraicSMTObligation", "Algebraic mask and offset shape obligation with concrete Keccak delegated to runtime checks", 30, "invariant_sol_runtime_fuzzer", 60},
		{"INV-GLOBAL", {{9, 11}}, "type(...) introspection", "CompilerOutputObligation", "Compiler output and frontend obligations for names, code values, interface ID, and integer bounds", 10, "invariant_sol_runtime_fuzzer", 60},

		{"INV-SRC", {{1, 4}}, "SPDX and pragmas", "FrontendStaticObligation", "Metadata inclusion, file-local pragma, version, and ABI coder scope checks", 10, "invariant_sol_frontend_fuzzer", 55},
		{"INV-SRC", {{5, 7}}, "Import symbol semantics", "FrontendStaticObligation", "Global namespace import-all, namespace import, and selective aliasing checks", 10, "invariant_import_fuzzer", 65},
		{"INV-SRC", {{8, 13}}, "VFS and import resolution", "AlgebraicSMTObligation", "VFS identity, callback failure, Standard JSON key, direct/relative classification, and relative algorithm checks", 30, "invariant_import_fuzzer", 75},
		{"INV-SRC", {{14, 17}}, "CLI/HFL paths", "AlgebraicSMTObligation", "Base/include order, CLI normalization/stripping, and allowed path checks", 30, "invariant_import_fuzzer", 70},
		{"INV-SRC", {{18, 20}}, "Remappings", "AlgebraicSMTObligation", "Remapping match, domain limitation, and priority checks", 30, "invariant_import_fuzzer", 70},
		{"INV-SRC", {{21, 21}}, "URL imports", "AlgebraicSMTObligation", "URL prefix treatment and file:// stripping checks", 30, "invariant_import_fuzzer", 55},

		{"INV-LAYOUT", {{1, 6}}, "Static, transient, and custom storage layout", "CompilerOutputObligation", "Compiler-output plus SMT layout arithmetic for storage spaces, packing, inheritance order, and layout-at base", 10, "invariant_metadata_layout_fuzzer", 70},
		{"INV-LAYOUT", {{7, 11}}, "Dynamic storage, mappings, bytes, strings", "AlgebraicSMTObligation", "Slot formula, key encoding, nested array, and short/long bytes/string obligations", 30, "invariant_metadata_layout_fuzzer", 70},
		{"INV-LAYOUT", {{12, 13}}, "Layout stability and JSON shape", "CompilerOutputObligation", "Storage layout JSON shape and storage interface classification checks", 10, "invariant_metadata_layout_fuzzer", 55},
		{"INV-LAYOUT", {{14, 18}}, "Memory and calldata layout", "ExecutionSMTObligation", "Execution obligations for reserved regions, monotonic allocation, arrays, calldata ABI layout, and constructor args", 60, "invariant_sol_runtime_fuzzer", 75},
		{"INV-LAYOUT", {{19, 22}}, "Transient storage runtime", "ExecutionSMTObligation", "Execution obligations for transient storage lifetime, ownership, mutability, and revert behavior", 60, "invariant_sol_runtime_fuzzer", 75},

		{"INV-TYPE", {{1, 7}}, "Primitive value types and integer operators", "AlgebraicSMTObligation", "Range, checked arithmetic, shift, division, modulo, exponentiation, and panic obligations", 30, "invariant_sol_runtime_fuzzer", 80},
		{"INV-TYPE", {{8, 9}}, "Address and contract types", "FrontendStaticObligation", "Conversion, inheritance convertibility, ABI/address representation, and member checks", 10, "invariant_sol_frontend_fuzzer", 60},
		{"INV-TYPE", {{10, 10}, {22, 27}}, "Fixed bytes, arrays, bytes/string, memory arrays, slices", "ExecutionSMTObligation", "Frontend plus execution obligations for indexing, lengths, bounds, allocation, and slices", 60, "invariant_sol_runtime_fuzzer", 75},
		{"INV-TYPE", {{11, 15}}, "Literals", "FrontendStaticObligation", "Literal parsing, precision, underscores, string/unicode/hex domains, and conversion checks", 10, "invariant_sol_frontend_fuzzer", 55},
		{"INV-TYPE", {{16, 19}}, "Enums, UDVTs, and function types", "FrontendStaticObligation", "Enum, UDVT, and function-type frontend checks plus execution obligation metadata for panics", 10, "invariant_sol_runtime_fuzzer", 70},
		{"INV-TYPE", {{20, 21}}, "Reference data locations and alias/copy", "ExecutionSMTObligation", "Copy-vs-alias execution obligations for storage, memory, and calldata", 60, "invariant_sol_runtime_fuzzer", 75},
		{"INV-TYPE", {{28, 30}}, "Mappings", "FrontendStaticObligation", "Mapping key restriction, default, non-enumerability, and storage-only location checks", 10, "invariant_sol_runtime_fuzzer", 65},
		{"INV-TYPE", {{31, 33}}, "Operators, ternary, delete", "ExecutionSMTObligation", "Common-type, selective ternary evaluation, and delete-effect obligations", 60, "invariant_sol_runtime_fuzzer", 70},
		{"INV-TYPE", {{34, 34}}, "Fixed point limitation", "FrontendStaticObligation", "Fixed/ufixed declaration and assignment rejection checks", 10, "invariant_sol_frontend_fuzzer", 45},

		{"INV-YUL", {{1, 4}}, "Yul syntax and literals", "FrontendStaticObligation", "Yul parser and SMT literal word obligation metadata", 10, "invariant_yul_fuzzer", 55},
		{"INV-YUL", {{5, 6}}, "Yul declarations and assignment", "FrontendStaticObligation", "Yul initialization, arity, type matching, and distinct LHS checks", 10, "invariant_yul_fuzzer", 55},
		{"INV-YUL", {{7, 9}}, "Yul control flow", "FrontendStaticObligation", "Yul static and formal control-mode checks", 10, "invariant_yul_fuzzer", 60},
		{"INV-YUL", {{10, 13}}, "Yul scoping, closures, value counts, type conversion", "FrontendStaticObligation", "Yul visibility, closure, shadowing, value count, and exact type matching checks", 10, "invariant_yul_fuzzer", 60},
		{"INV-YUL", {{14, 17}}, "Yul formal evaluation", "AlgebraicSMTObligation", "Algebraic obligations over formal block, statement, function-call, and conditional evaluation rules", 30, "invariant_yul_fuzzer", 70}
	};
	return ruleSet;
}

std::string trimCopy(std::string _value)
{
	boost::algorithm::trim(_value);
	return _value;
}

std::vector<std::string> splitLines(std::string const& _contents)
{
	std::vector<std::string> lines;
	std::stringstream input(_contents);
	std::string line;
	while (std::getline(input, line))
	{
		if (!line.empty() && line.back() == '\r')
			line.pop_back();
		lines.emplace_back(std::move(line));
	}
	return lines;
}

std::string idPrefix(std::string const& _id)
{
	auto firstDash = _id.find('-');
	auto secondDash = _id.find('-', firstDash == std::string::npos ? firstDash : firstDash + 1);
	if (firstDash == std::string::npos || secondDash == std::string::npos)
		throw std::runtime_error("Malformed invariant ID: " + _id);
	return _id.substr(firstDash + 1, secondDash - firstDash - 1);
}

int idNumber(std::string const& _id)
{
	auto lastDash = _id.rfind('-');
	if (lastDash == std::string::npos)
		throw std::runtime_error("Malformed invariant ID: " + _id);
	return std::stoi(_id.substr(lastDash + 1));
}

bool ruleMatches(Rule const& _rule, std::string const& _id)
{
	if (!boost::algorithm::starts_with(_id, _rule.prefix + "-"))
		return false;
	int const number = idNumber(_id);
	return std::any_of(_rule.ranges.begin(), _rule.ranges.end(), [number](auto const& _range) {
		return _range.first <= number && number <= _range.second;
	});
}

void appendField(PendingInvariant& _pending, std::string const& _line)
{
	if (!_pending.currentField)
		return;
	auto& value = _pending.fields[*_pending.currentField];
	if (!value.empty())
		value += "\n";
	value += trimCopy(_line);
}

std::optional<Invariant> finishPending(PendingInvariant& _pending)
{
	if (_pending.invariant.id.empty())
		return std::nullopt;

	for (auto const& field: c_requiredFields)
	{
		if (!_pending.fields.count(field) || trimCopy(_pending.fields[field]).empty())
			throw std::runtime_error("Missing required field '" + field + "' for invariant " + _pending.invariant.id);
	}

	_pending.invariant.formalStatement = trimCopy(_pending.fields["Formal statement"]);
	_pending.invariant.interpretation = trimCopy(_pending.fields["Interpretation"]);
	_pending.invariant.preconditionsScope = trimCopy(_pending.fields["Preconditions/scope"]);
	_pending.invariant.citations = trimCopy(_pending.fields["Citations"]);
	return _pending.invariant;
}

Json registryToJson(std::vector<Invariant> const& _registry)
{
	Json result = Json::array();
	for (auto const& invariant: _registry)
		result.push_back(toJson(invariant));
	return result;
}

std::string makeRunId(std::string const& _registryHash)
{
	auto const now = std::chrono::system_clock::now().time_since_epoch();
	auto const micros = std::chrono::duration_cast<std::chrono::microseconds>(now).count();
	return "run-" + _registryHash.substr(0, 12) + "-" + std::to_string(micros);
}

Json statusEnvelope(std::string const& _runId, std::string const& _registryHash, std::string const& _version)
{
	Json result;
	result["run_id"] = _runId;
	result["registry_hash"] = _registryHash;
	result["solidity_version"] = _version;
	result["backend_version"] = "verification-tool/1";
	return result;
}

bool containsText(Invariant const& _invariant, std::string _needle)
{
	if (_needle.empty())
		return true;
	boost::algorithm::to_lower(_needle);
	std::string haystack =
		_invariant.id + "\n" +
		_invariant.title + "\n" +
		_invariant.formalStatement + "\n" +
		_invariant.interpretation + "\n" +
		_invariant.preconditionsScope + "\n" +
		_invariant.citations;
	boost::algorithm::to_lower(haystack);
	return haystack.find(_needle) != std::string::npos;
}

void increment(Json& _object, std::string const& _key)
{
	_object[_key] = _object.value(_key, 0) + 1;
}

} // namespace

std::string toString(InvariantStatus _status)
{
	switch (_status)
	{
	case InvariantStatus::Registered:
		return "registered";
	case InvariantStatus::SymbolicQueued:
		return "symbolic_queued";
	case InvariantStatus::SymbolicProved:
		return "symbolic_proved";
	case InvariantStatus::SymbolicCounterexample:
		return "symbolic_counterexample";
	case InvariantStatus::SymbolicInconclusive:
		return "symbolic_inconclusive";
	case InvariantStatus::FuzzQueued:
		return "fuzz_queued";
	case InvariantStatus::FuzzCounterexample:
		return "fuzz_counterexample";
	case InvariantStatus::FuzzNoFindings:
		return "fuzz_no_findings";
	case InvariantStatus::BlockedByTooling:
		return "blocked_by_tooling";
	}
	throw std::runtime_error("Unhandled invariant status.");
}

std::string toString(JobState _state)
{
	switch (_state)
	{
	case JobState::Queued:
		return "queued";
	case JobState::Running:
		return "running";
	case JobState::Completed:
		return "completed";
	case JobState::TimedOut:
		return "timed_out";
	case JobState::Failed:
		return "failed";
	case JobState::Cancelled:
		return "cancelled";
	}
	throw std::runtime_error("Unhandled job state.");
}

InvariantStatus invariantStatusFromString(std::string const& _status)
{
	for (InvariantStatus status: {
		InvariantStatus::Registered,
		InvariantStatus::SymbolicQueued,
		InvariantStatus::SymbolicProved,
		InvariantStatus::SymbolicCounterexample,
		InvariantStatus::SymbolicInconclusive,
		InvariantStatus::FuzzQueued,
		InvariantStatus::FuzzCounterexample,
		InvariantStatus::FuzzNoFindings,
		InvariantStatus::BlockedByTooling
	})
		if (toString(status) == _status)
			return status;
	throw std::runtime_error("Unknown invariant status: " + _status);
}

JobState transitionJobState(JobState _state, JobEvent _event)
{
	if (_state == JobState::Completed || _state == JobState::TimedOut || _state == JobState::Failed || _state == JobState::Cancelled)
		return _state;

	switch (_event)
	{
	case JobEvent::Start:
		return _state == JobState::Queued ? JobState::Running : _state;
	case JobEvent::Complete:
		return _state == JobState::Running || _state == JobState::Queued ? JobState::Completed : _state;
	case JobEvent::Timeout:
		return JobState::TimedOut;
	case JobEvent::Fail:
		return JobState::Failed;
	case JobEvent::Cancel:
		return JobState::Cancelled;
	}
	throw std::runtime_error("Unhandled job event.");
}

Json toJson(Invariant const& _invariant)
{
	Json result;
	result["id"] = _invariant.id;
	result["title"] = _invariant.title;
	result["source_file"] = _invariant.sourceFile;
	result["source_line"] = _invariant.sourceLine;
	result["formal_statement"] = _invariant.formalStatement;
	result["interpretation"] = _invariant.interpretation;
	result["preconditions_scope"] = _invariant.preconditionsScope;
	result["citations"] = _invariant.citations;
	return result;
}

Json toJson(Strategy const& _strategy)
{
	Json result;
	result["id"] = _strategy.id;
	result["class"] = _strategy.className;
	result["symbolic_builder"] = _strategy.symbolicBuilder;
	result["symbolic_strategy"] = _strategy.symbolicStrategy;
	result["symbolic_timeout_seconds"] = _strategy.symbolicTimeoutSeconds;
	result["fuzz_fallback"] = _strategy.fuzzFallback;
	result["default_priority"] = _strategy.defaultPriority;
	return result;
}

Json toJson(Job const& _job)
{
	Json result;
	result["job_id"] = _job.jobId;
	result["run_id"] = _job.runId;
	result["type"] = _job.type;
	result["state"] = toString(_job.state);
	result["ids"] = _job.ids;
	result["created_symbolic_attempts"] = _job.createdSymbolicAttempts;
	result["artifact_directory"] = _job.artifactDirectory.generic_string();
	result["latest_log_excerpt"] = _job.logExcerpt;
	return result;
}

std::string detectSolidityVersion(fs::path const& _cmakeLists)
{
	std::ifstream input(_cmakeLists.string());
	if (!input)
		throw std::runtime_error("Cannot open CMakeLists.txt: " + _cmakeLists.string());
	std::stringstream buffer;
	buffer << input.rdbuf();
	std::smatch match;
	std::regex versionRegex("set\\s*\\(\\s*PROJECT_VERSION\\s+\"([^\"]+)\"\\s*\\)");
	std::string contents = buffer.str();
	if (!std::regex_search(contents, match, versionRegex))
		throw std::runtime_error("Could not detect PROJECT_VERSION in " + _cmakeLists.string());
	return match[1].str();
}

std::vector<Invariant> parseMarkdownRegistry(std::string const& _contents, std::string const& _sourceFile)
{
	if (fs::path(_sourceFile).filename() == "ambiguities.md")
		throw std::runtime_error("Refusing to load verification/ambiguities.md as settled invariant registry input.");

	std::vector<Invariant> result;
	PendingInvariant pending;
	std::regex headingRegex(R"(^###\s+((?:INV|AMB)-[A-Z]+-\d{3})\s+-\s+(.+?)\s*$)");
	std::regex fieldRegex(R"(^-\s+(Formal statement|Interpretation|Preconditions/scope|Citations):\s*(.*)$)");

	auto const lines = splitLines(_contents);
	for (size_t index = 0; index < lines.size(); ++index)
	{
		std::string const& line = lines[index];
		std::smatch match;
		if (std::regex_match(line, match, headingRegex))
		{
			if (auto finished = finishPending(pending))
				result.emplace_back(std::move(*finished));

			std::string id = match[1].str();
			if (boost::algorithm::starts_with(id, "AMB-"))
				throw std::runtime_error("Refusing to load ambiguity entry " + id + " from " + _sourceFile);
			if (!boost::algorithm::starts_with(id, "INV-"))
				throw std::runtime_error("Unknown invariant ID prefix for " + id);
			std::string prefix = idPrefix(id);
			if (!c_allowedPrefixes.count(prefix))
				throw std::runtime_error("Unknown invariant ID prefix '" + prefix + "' for " + id);

			pending = {};
			pending.invariant.id = std::move(id);
			pending.invariant.title = trimCopy(match[2].str());
			pending.invariant.sourceFile = _sourceFile;
			pending.invariant.sourceLine = index + 1;
			continue;
		}

		if (pending.invariant.id.empty())
			continue;

		if (std::regex_match(line, match, fieldRegex))
		{
			std::string field = match[1].str();
			if (pending.fields.count(field))
				throw std::runtime_error("Duplicate field '" + field + "' for invariant " + pending.invariant.id);
			pending.currentField = field;
			pending.fields[field] = trimCopy(match[2].str());
			continue;
		}

		if (boost::algorithm::starts_with(line, "### "))
			throw std::runtime_error("Malformed invariant heading near line " + std::to_string(index + 1) + " in " + _sourceFile);

		appendField(pending, line);
	}

	if (auto finished = finishPending(pending))
		result.emplace_back(std::move(*finished));
	return result;
}

std::vector<Invariant> loadRegistry(fs::path const& _verificationDirectory)
{
	if (!fs::is_directory(_verificationDirectory))
		throw std::runtime_error("Verification directory does not exist: " + _verificationDirectory.string());

	std::vector<fs::path> files;
	for (auto const& entry: boost::iterator_range<fs::directory_iterator>(fs::directory_iterator(_verificationDirectory), fs::directory_iterator()))
		if (fs::is_regular_file(entry.path()) && entry.path().extension() == ".md")
		{
			if (entry.path().filename() == "ambiguities.md")
				continue;
			files.emplace_back(entry.path());
		}

	std::sort(files.begin(), files.end());

	std::vector<Invariant> registry;
	std::set<std::string> ids;
	for (auto const& file: files)
	{
		std::ifstream input(file.string());
		if (!input)
			throw std::runtime_error("Cannot open verification markdown file: " + file.string());
		std::stringstream buffer;
		buffer << input.rdbuf();
		std::string sourceFile = (fs::path("verification") / file.filename()).generic_string();
		for (auto invariant: parseMarkdownRegistry(buffer.str(), sourceFile))
		{
			if (!ids.insert(invariant.id).second)
				throw std::runtime_error("Duplicate invariant ID: " + invariant.id);
			registry.emplace_back(std::move(invariant));
		}
	}

	if (registry.size() != 202)
		throw std::runtime_error("Expected 202 settled invariants, loaded " + std::to_string(registry.size()));

	return registry;
}

std::string registryHash(std::vector<Invariant> const& _registry)
{
	std::string const serialized = util::jsonCompactPrint(registryToJson(_registry));
	return picosha2::hash256_hex_string(serialized);
}

Strategy classifyInvariant(Invariant const& _invariant)
{
	std::vector<Rule const*> matches;
	for (auto const& rule: rules())
		if (ruleMatches(rule, _invariant.id))
			matches.emplace_back(&rule);

	if (matches.empty())
		throw std::runtime_error("No verification strategy rule for invariant " + _invariant.id);
	if (matches.size() > 1)
		throw std::runtime_error("Multiple verification strategy rules for invariant " + _invariant.id);

	Rule const& rule = *matches.front();
	return Strategy{
		_invariant.id,
		rule.className,
		rule.symbolicBuilder,
		rule.symbolicStrategy,
		rule.symbolicTimeoutSeconds,
		rule.fuzzFallback,
		rule.defaultPriority
	};
}

std::vector<Strategy> classifyRegistry(std::vector<Invariant> const& _registry)
{
	std::vector<Strategy> result;
	result.reserve(_registry.size());
	std::set<std::string> ids;
	for (auto const& invariant: _registry)
	{
		auto strategy = classifyInvariant(invariant);
		if (!ids.insert(strategy.id).second)
			throw std::runtime_error("Duplicate strategy ID: " + strategy.id);
		result.emplace_back(std::move(strategy));
	}
	return result;
}

Strategy const& strategyById(std::vector<Strategy> const& _strategies, std::string const& _id)
{
	auto it = std::find_if(_strategies.begin(), _strategies.end(), [&](Strategy const& _strategy) {
		return _strategy.id == _id;
	});
	if (it == _strategies.end())
		throw std::runtime_error("Unknown invariant strategy: " + _id);
	return *it;
}

std::string cacheKey(CacheKeyInput const& _input)
{
	Json value;
	value["source_contents"] = _input.sourceContents;
	value["compiler_settings"] = _input.compilerSettings;
	value["compiler_binary_hash"] = _input.compilerBinaryHash;
	value["evm_version"] = _input.evmVersion;
	value["metadata_settings"] = _input.metadataSettings;
	value["model_checker_settings"] = _input.modelCheckerSettings;
	value["target_outputs"] = _input.targetOutputs;
	return picosha2::hash256_hex_string(util::jsonCompactPrint(value));
}

Json mcpToolSchemas()
{
	Json tools = Json::array();
	auto addTool = [&](std::string const& _name, Json _properties, std::vector<std::string> _required = {}) {
		Json tool;
		tool["name"] = _name;
		tool["description"] = "Solidity invariant verification conductor tool: " + _name;
		tool["inputSchema"] = {
			{"type", "object"},
			{"properties", std::move(_properties)},
			{"required", std::move(_required)}
		};
		tools.push_back(std::move(tool));
	};

	addTool("list_invariants", {{"filter", {{"type", "object"}}}});
	addTool("show_invariant", {{"id", {{"type", "string"}}}}, {"id"});
	addTool("show_strategy", {{"id", {{"type", "string"}}}}, {"id"});
	addTool("launch_symbolic_job", {{"ids", {{"type", "array"}, {"items", {{"type", "string"}}}}}, {"budget", {{"type", "object"}}}}, {"ids"});
	addTool("launch_fuzz_job", {{"ids", {{"type", "array"}, {"items", {{"type", "string"}}}}}, {"budget", {{"type", "object"}}}, {"corpus", {{"type", "string"}}}}, {"ids"});
	addTool("job_status", {{"job_id", {{"type", "string"}}}}, {"job_id"});
	addTool("get_job_artifacts", {{"job_id", {{"type", "string"}}}, {"kind", {{"type", "string"}, {"enum", {"logs", "queries", "counterexamples", "coverage", "reports", "all"}}}}}, {"job_id"});
	addTool("explain_strategy", {{"id", {{"type", "string"}}}}, {"id"});
	addTool("progress_report", {{"run_id", {{"type", "string"}}}, {"format", {{"type", "string"}, {"enum", {"json", "markdown"}}}}}, {"run_id"});
	return tools;
}

VerificationRun::VerificationRun(
	std::vector<Invariant> _registry,
	std::vector<Strategy> _strategies,
	std::string _solidityVersion,
	fs::path _artifactRoot
):
	m_registry(std::move(_registry)),
	m_strategies(std::move(_strategies)),
	m_solidityVersion(std::move(_solidityVersion)),
	m_registryHash(registryHash(m_registry)),
	m_runId(makeRunId(m_registryHash)),
	m_runDirectory(_artifactRoot / m_runId)
{
	if (m_registry.size() != m_strategies.size())
		throw std::runtime_error("Registry/strategy size mismatch.");
	for (auto const& invariant: m_registry)
		m_statuses[invariant.id] = InvariantStatus::Registered;

	fs::create_directories(m_runDirectory / "logs");
	fs::create_directories(m_runDirectory / "queries");
	fs::create_directories(m_runDirectory / "counterexamples");
	fs::create_directories(m_runDirectory / "coverage");
	fs::create_directories(m_runDirectory / "reports");
	fs::create_directories(m_runDirectory / "minimized-inputs");
	fs::create_directories(m_runDirectory / "jobs");
	writeRegistrySnapshot();
}

Invariant const& VerificationRun::invariantById(std::string const& _id) const
{
	auto it = std::find_if(m_registry.begin(), m_registry.end(), [&](Invariant const& _invariant) {
		return _invariant.id == _id;
	});
	if (it == m_registry.end())
		throw std::runtime_error("Unknown invariant: " + _id);
	return *it;
}

InvariantStatus VerificationRun::status(std::string const& _id) const
{
	auto it = m_statuses.find(_id);
	if (it == m_statuses.end())
		throw std::runtime_error("Unknown invariant status ID: " + _id);
	return it->second;
}

std::vector<Invariant> VerificationRun::listInvariants(
	std::set<std::string> const& _ids,
	std::set<std::string> const& _prefixes,
	std::set<std::string> const& _sourceFiles,
	std::set<std::string> const& _classes,
	std::set<InvariantStatus> const& _statuses,
	std::string const& _text
) const
{
	std::vector<Invariant> result;
	for (auto const& invariant: m_registry)
	{
		auto const& strategy = strategyById(m_strategies, invariant.id);
		if (!_ids.empty() && !_ids.count(invariant.id))
			continue;
		if (!_prefixes.empty() && !_prefixes.count(idPrefix(invariant.id)))
			continue;
		if (!_sourceFiles.empty() && !_sourceFiles.count(invariant.sourceFile))
			continue;
		if (!_classes.empty() && !_classes.count(strategy.className))
			continue;
		if (!_statuses.empty() && !_statuses.count(status(invariant.id)))
			continue;
		if (!containsText(invariant, _text))
			continue;
		result.emplace_back(invariant);
	}
	return result;
}

Job VerificationRun::launchSymbolicJob(std::vector<std::string> const& _ids, uint32_t _timeoutSeconds, uint32_t _priority)
{
	ensureKnownIds(_ids);
	Job job = makeJob("symbolic", _ids);
	job.state = transitionJobState(job.state, JobEvent::Start);
	for (auto const& id: _ids)
		recordSymbolicAttempt(id, strategyById(m_strategies, id), job, _timeoutSeconds, _priority);
	job.state = transitionJobState(job.state, JobEvent::Complete);
	job.logExcerpt = "Recorded symbolic-first attempts for " + std::to_string(_ids.size()) + " invariant(s).";
	writeJson(m_runDirectory / "jobs" / (job.jobId + ".json"), toJson(job));
	writeJson(m_runDirectory / "reports" / "progress.json", progressReportJson());
	writeText(m_runDirectory / "reports" / "progress.md", progressReportMarkdown());
	return job;
}

Job VerificationRun::launchFuzzJob(std::vector<std::string> const& _ids, uint32_t _seconds, uint32_t _maxInputs, uint32_t _priority, std::string const& _corpus)
{
	ensureKnownIds(_ids);
	Job job = makeJob("fuzz", _ids);
	job.state = transitionJobState(job.state, JobEvent::Start);
	for (auto const& id: _ids)
	{
		auto const& strategy = strategyById(m_strategies, id);
		if (!m_symbolicAttempts.count(id))
			recordSymbolicAttempt(id, strategy, job, strategy.symbolicTimeoutSeconds, _priority);
		recordFuzzAttempt(id, strategy, job, _seconds, _maxInputs, _priority, _corpus);
	}
	job.state = transitionJobState(job.state, JobEvent::Complete);
	job.logExcerpt = "Recorded fuzz fallback scheduling for " + std::to_string(_ids.size()) + " invariant(s).";
	writeJson(m_runDirectory / "jobs" / (job.jobId + ".json"), toJson(job));
	writeJson(m_runDirectory / "reports" / "progress.json", progressReportJson());
	writeText(m_runDirectory / "reports" / "progress.md", progressReportMarkdown());
	return job;
}

Json VerificationRun::progressReportJson() const
{
	Json result = statusEnvelope(m_runId, m_registryHash, m_solidityVersion);
	Json byStatus = Json::object();
	Json bySource = Json::object();
	Json byClass = Json::object();
	Json byStrategy = Json::object();

	for (auto const& invariant: m_registry)
	{
		auto const& strategy = strategyById(m_strategies, invariant.id);
		increment(byStatus, toString(status(invariant.id)));
		increment(bySource, invariant.sourceFile);
		increment(byClass, strategy.className);
		increment(byStrategy, strategy.symbolicBuilder);
	}

	result["total_invariants"] = m_registry.size();
	result["counts_by_status"] = byStatus;
	result["counts_by_source_file"] = bySource;
	result["counts_by_class"] = byClass;
	result["counts_by_symbolic_strategy"] = byStrategy;
	result["artifact_directory"] = m_runDirectory.generic_string();
	return result;
}

std::string VerificationRun::progressReportMarkdown() const
{
	Json report = progressReportJson();
	std::ostringstream out;
	out << "# Verification Progress\n\n";
	out << "- Run ID: `" << m_runId << "`\n";
	out << "- Registry hash: `" << m_registryHash << "`\n";
	out << "- Solidity version: `" << m_solidityVersion << "`\n";
	out << "- Total invariants: " << m_registry.size() << "\n\n";
	out << "## Counts by status\n\n";
	for (auto const& item: report["counts_by_status"].items())
		out << "- `" << item.key() << "`: " << item.value() << "\n";
	out << "\n## Counts by symbolic strategy\n\n";
	for (auto const& item: report["counts_by_symbolic_strategy"].items())
		out << "- `" << item.key() << "`: " << item.value() << "\n";
	return out.str();
}

Json VerificationRun::artifactListing(std::string const& _kind) const
{
	Json result = statusEnvelope(m_runId, m_registryHash, m_solidityVersion);
	Json files = Json::array();
	std::map<std::string, std::vector<std::string>> directories{
		{"logs", {"logs"}},
		{"queries", {"queries"}},
		{"counterexamples", {"counterexamples", "minimized-inputs"}},
		{"coverage", {"coverage"}},
		{"reports", {"reports"}},
		{"all", {"logs", "queries", "counterexamples", "coverage", "reports", "minimized-inputs", "jobs"}}
	};
	if (!directories.count(_kind))
		throw std::runtime_error("Unknown artifact kind: " + _kind);

	for (auto const& directory: directories[_kind])
	{
		fs::path path = m_runDirectory / directory;
		if (!fs::is_directory(path))
			continue;
		for (auto const& entry: boost::iterator_range<fs::directory_iterator>(fs::directory_iterator(path), fs::directory_iterator()))
			if (fs::is_regular_file(entry.path()))
			{
				Json file;
				file["path"] = entry.path().generic_string();
				file["size_bytes"] = fs::file_size(entry.path());
				files.push_back(std::move(file));
			}
	}
	result["artifacts"] = files;
	return result;
}

void VerificationRun::writeRegistrySnapshot() const
{
	Json snapshot = statusEnvelope(m_runId, m_registryHash, m_solidityVersion);
	snapshot["invariants"] = registryToJson(m_registry);
	Json strategies = Json::array();
	for (auto const& strategy: m_strategies)
		strategies.push_back(toJson(strategy));
	snapshot["strategies"] = std::move(strategies);
	writeJson(m_runDirectory / "registry.snapshot.json", snapshot);
}

void VerificationRun::writeText(fs::path const& _path, std::string const& _contents) const
{
	fs::create_directories(_path.parent_path());
	std::ofstream output(_path.string());
	if (!output)
		throw std::runtime_error("Cannot write artifact: " + _path.string());
	output << _contents;
}

void VerificationRun::writeJson(fs::path const& _path, Json const& _json) const
{
	writeText(_path, util::jsonPrettyPrint(_json) + "\n");
}

Job VerificationRun::makeJob(std::string _type, std::vector<std::string> _ids)
{
	Job job;
	job.runId = m_runId;
	job.jobId = _type + "-" + std::to_string(m_nextJob++);
	job.type = std::move(_type);
	job.ids = std::move(_ids);
	job.artifactDirectory = m_runDirectory;
	return job;
}

void VerificationRun::recordSymbolicAttempt(std::string const& _id, Strategy const& _strategy, Job& _job, uint32_t _timeoutSeconds, uint32_t _priority)
{
	m_statuses[_id] = InvariantStatus::SymbolicQueued;
	Json attempt = statusEnvelope(m_runId, m_registryHash, m_solidityVersion);
	attempt["job_id"] = _job.jobId;
	attempt["id"] = _id;
	attempt["status"] = toString(InvariantStatus::SymbolicInconclusive);
	attempt["symbolic_builder"] = _strategy.symbolicBuilder;
	attempt["symbolic_strategy"] = _strategy.symbolicStrategy;
	attempt["timeout_seconds"] = _timeoutSeconds == 0 ? _strategy.symbolicTimeoutSeconds : _timeoutSeconds;
	attempt["priority"] = _priority == 0 ? _strategy.defaultPriority : _priority;
	attempt["solver_result"] = "not_run";
	attempt["reason"] = "Generic obligation recorded; concrete solver execution is delegated to existing in-repo solver interfaces when enabled for a future runner.";
	writeJson(m_runDirectory / "logs" / (_id + ".symbolic.json"), attempt);

	std::ostringstream query;
	query << "; " << _id << "\n";
	query << "; builder: " << _strategy.symbolicBuilder << "\n";
	query << "; class: " << _strategy.className << "\n";
	query << "; strategy: " << _strategy.symbolicStrategy << "\n";
	query << "(set-logic ALL)\n";
	query << "; concrete obligation encoding is supplied by the selected in-repo builder.\n";
	query << "(check-sat)\n";
	writeText(m_runDirectory / "queries" / (_id + ".smt2"), query.str());

	m_symbolicAttempts.insert(_id);
	_job.createdSymbolicAttempts.emplace_back(_id);
	m_statuses[_id] = InvariantStatus::SymbolicInconclusive;
}

void VerificationRun::recordFuzzAttempt(std::string const& _id, Strategy const& _strategy, Job& _job, uint32_t _seconds, uint32_t _maxInputs, uint32_t _priority, std::string const& _corpus)
{
	m_statuses[_id] = InvariantStatus::FuzzQueued;
	Json attempt = statusEnvelope(m_runId, m_registryHash, m_solidityVersion);
	attempt["job_id"] = _job.jobId;
	attempt["id"] = _id;
	attempt["status"] = toString(InvariantStatus::BlockedByTooling);
	attempt["fuzzer"] = _strategy.fuzzFallback;
	attempt["class"] = _strategy.className;
	attempt["seconds"] = _seconds;
	attempt["max_inputs"] = _maxInputs;
	attempt["priority"] = _priority == 0 ? _strategy.defaultPriority : _priority;
	attempt["corpus"] = _corpus;
	attempt["reason"] = "Fuzz fallback was scheduled after a symbolic attempt record; libFuzzer execution is not started by this conductor-only backend invocation.";
	writeJson(m_runDirectory / "logs" / (_id + ".fuzz.json"), attempt);

	Json coverage = statusEnvelope(m_runId, m_registryHash, m_solidityVersion);
	coverage["id"] = _id;
	coverage["fuzzer"] = _strategy.fuzzFallback;
	coverage["edge_coverage"] = 0;
	coverage["phase_coverage"] = Json::object();
	coverage["oracle_coverage"] = Json::object();
	writeJson(m_runDirectory / "coverage" / (_id + ".json"), coverage);

	writeText(
		m_runDirectory / "minimized-inputs" / (_id + ".txt"),
		"No minimized input: fuzzer execution was not started by the conductor-only backend invocation.\n"
	);
	m_statuses[_id] = InvariantStatus::BlockedByTooling;
}

void VerificationRun::ensureKnownIds(std::vector<std::string> const& _ids) const
{
	if (_ids.empty())
		throw std::runtime_error("At least one invariant ID is required.");
	for (auto const& id: _ids)
		(void)invariantById(id);
}

} // namespace solidity::tools::verification

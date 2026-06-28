// SPDX-License-Identifier: GPL-3.0
pragma solidity >=0.8.0;

contract D {}

contract C {
    function eq(D a, D b) public pure returns (bool) {
        return a == b;
    }

    function ne(D a, D b) public pure returns (bool) {
        return a != b;
    }
}

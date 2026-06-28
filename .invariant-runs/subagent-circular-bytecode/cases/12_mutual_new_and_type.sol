contract Base {
    function make() public returns (Derived) {
        return new Derived();
    }
}

contract Derived is Base {
    function code() public pure returns (bytes memory) {
        return type(Base).creationCode;
    }
}
